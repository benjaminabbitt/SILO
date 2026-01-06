"""Tests for configuration loading."""

import pytest
import tempfile
from pathlib import Path

from silo.data_sources.config import (
    DataSourceConfig,
    APIConfig,
    load_config,
    load_config_from_string,
)


class TestAPIConfig:
    """Test APIConfig model."""

    def test_default_timeout(self):
        """Test default timeout is 30 seconds."""
        config = APIConfig(base_url="https://example.com")
        assert config.timeout == 30

    def test_custom_timeout(self):
        """Test custom timeout."""
        config = APIConfig(base_url="https://example.com", timeout=60)
        assert config.timeout == 60

    def test_api_key_optional(self):
        """Test API key is optional."""
        config = APIConfig(base_url="https://example.com")
        assert config.api_key is None


class TestLoadConfig:
    """Test configuration file loading."""

    def test_load_minimal_config(self):
        """Test loading minimal YAML config."""
        yaml_content = """
regulations: []
"""
        config = load_config_from_string(yaml_content)
        assert config.regulations == []

    def test_load_full_config(self):
        """Test loading full YAML config with all sections."""
        yaml_content = """
opensecrets:
  base_url: https://www.opensecrets.org/api/
  api_key: test_key
  timeout: 30

census:
  base_url: https://api.census.gov/data/
  timeout: 60

regulation_definitions:
  - name: Test Regulation
    total_annual_cost: 1000000
    num_beneficiaries: 100
    num_cost_bearers: 1000000
"""
        config = load_config_from_string(yaml_content)
        assert config.opensecrets.api_key == "test_key"
        assert config.census.timeout == 60
        assert len(config.regulation_definitions) == 1

    def test_load_from_file(self, tmp_path):
        """Test loading config from file."""
        config_file = tmp_path / "config.yaml"
        config_file.write_text("""
opensecrets:
  base_url: https://example.com
  api_key: file_test_key
""")
        config = load_config(config_file)
        assert config.opensecrets.api_key == "file_test_key"

    def test_file_not_found(self):
        """Test error when file doesn't exist."""
        with pytest.raises(FileNotFoundError):
            load_config("/nonexistent/path/config.yaml")

    def test_empty_config(self):
        """Test loading empty config file."""
        yaml_content = ""
        config = load_config_from_string(yaml_content)
        assert config.opensecrets is None
        assert config.census is None

    def test_static_data_config(self):
        """Test loading static data configuration."""
        yaml_content = """
static_data:
  data:
    regulations:
      Sugar Program:
        total_annual_cost: 3000000000
        num_beneficiaries: 4500
        num_cost_bearers: 330000000
"""
        config = load_config_from_string(yaml_content)
        assert config.static_data is not None
        assert "regulations" in config.static_data.data


class TestRegulationDefinitions:
    """Test inline regulation definitions in config."""

    def test_parse_regulation_definitions(self):
        """Test parsing regulation definitions from YAML."""
        yaml_content = """
regulation_definitions:
  - name: Sugar Program
    total_annual_cost: 3000000000
    num_beneficiaries: 4500
    num_cost_bearers: 330000000
    leverage:
      lobby: 6
      size: 10
      revolving_door: 8
      geographic_concentration: 8
    opposition:
      organization: 1
      lobby: 1
      salience: 1.5
      preexisting_infrastructure: 1
"""
        config = load_config_from_string(yaml_content)
        assert len(config.regulation_definitions) == 1

        reg_def = config.regulation_definitions[0]
        assert reg_def["name"] == "Sugar Program"
        assert reg_def["total_annual_cost"] == 3_000_000_000
        assert reg_def["leverage"]["lobby"] == 6
