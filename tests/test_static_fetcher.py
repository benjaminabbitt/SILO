"""Tests for static data fetcher."""

import pytest
import tempfile
from pathlib import Path

from silo.data_sources.static import StaticDataFetcher
from silo.domain.models import FavorismClassification, SILOScore


class TestStaticDataFetcher:
    """Test StaticDataFetcher."""

    @pytest.fixture
    def sample_data(self):
        """Sample regulation data."""
        return {
            "regulations": {
                "Sugar Program": {
                    "description": "U.S. Sugar price supports",
                    "total_annual_cost": 3_000_000_000,
                    "num_beneficiaries": 4_500,
                    "num_cost_bearers": 330_000_000,
                    "leverage": {
                        "lobby": 6,
                        "size": 10,
                        "revolving_door": 8,
                        "geographic_concentration": 8,
                    },
                    "opposition": {
                        "organization": 1,
                        "lobby": 1,
                        "salience": 1.5,
                        "preexisting_infrastructure": 1,
                    },
                },
                "Jones Act": {
                    "total_annual_cost": 1_000_000_000,
                    "num_beneficiaries": 5_000,
                    "num_cost_bearers": 330_000_000,
                    "leverage": {
                        "lobby": 7,
                        "size": 7,
                        "revolving_door": 7,
                        "geographic_concentration": 7,
                    },
                    "opposition": {
                        "organization": 2,
                        "lobby": 2,
                        "salience": 3,
                        "preexisting_infrastructure": 2,
                    },
                },
            }
        }

    def test_init_with_data(self, sample_data):
        """Test initializing with data dictionary."""
        fetcher = StaticDataFetcher(data=sample_data)
        assert fetcher._data == sample_data

    def test_get_regulation(self, sample_data):
        """Test getting a regulation by name."""
        fetcher = StaticDataFetcher(data=sample_data)
        reg = fetcher.get_regulation("Sugar Program")

        assert reg is not None
        assert reg.name == "Sugar Program"
        assert reg.total_annual_cost == 3_000_000_000
        assert reg.num_beneficiaries == 4_500
        assert reg.leverage.lobby == 6

    def test_get_nonexistent_regulation(self, sample_data):
        """Test getting a regulation that doesn't exist."""
        fetcher = StaticDataFetcher(data=sample_data)
        reg = fetcher.get_regulation("Nonexistent")
        assert reg is None

    def test_get_all_regulations(self, sample_data):
        """Test getting all regulations."""
        fetcher = StaticDataFetcher(data=sample_data)
        regs = fetcher.get_all_regulations()

        assert len(regs) == 2
        names = [r.name for r in regs]
        assert "Sugar Program" in names
        assert "Jones Act" in names

    @pytest.mark.asyncio
    async def test_health_check(self, sample_data):
        """Test health check always returns True."""
        fetcher = StaticDataFetcher(data=sample_data)
        assert await fetcher.health_check() is True

    @pytest.mark.asyncio
    async def test_fetch(self, sample_data):
        """Test fetch method."""
        fetcher = StaticDataFetcher(data=sample_data)
        result = await fetcher.fetch("regulations")
        assert "Sugar Program" in result

    def test_add_regulation(self):
        """Test adding a regulation."""
        fetcher = StaticDataFetcher()
        fetcher.add_regulation("New Reg", {
            "total_annual_cost": 1_000_000,
            "num_beneficiaries": 100,
            "num_cost_bearers": 1_000_000,
        })

        assert "New Reg" in fetcher._data["regulations"]

    def test_load_from_file(self, sample_data, tmp_path):
        """Test loading data from YAML file."""
        import yaml

        config_file = tmp_path / "regulations.yaml"
        with open(config_file, "w") as f:
            yaml.dump(sample_data, f)

        fetcher = StaticDataFetcher(file_path=str(config_file))
        reg = fetcher.get_regulation("Sugar Program")
        assert reg is not None
        assert reg.name == "Sugar Program"

    def test_save_to_file(self, sample_data, tmp_path):
        """Test saving data to YAML file."""
        fetcher = StaticDataFetcher(data=sample_data)
        output_file = tmp_path / "output.yaml"

        fetcher.save_to_file(str(output_file))

        assert output_file.exists()

        # Load and verify
        fetcher2 = StaticDataFetcher(file_path=str(output_file))
        reg = fetcher2.get_regulation("Sugar Program")
        assert reg is not None

    def test_default_leverage_values(self):
        """Test default leverage values when not specified."""
        fetcher = StaticDataFetcher(data={
            "regulations": {
                "Minimal": {
                    "total_annual_cost": 1_000_000,
                    "num_beneficiaries": 100,
                    "num_cost_bearers": 1_000_000,
                }
            }
        })
        reg = fetcher.get_regulation("Minimal")

        # Should use default value of 5 for unspecified components
        assert reg.leverage.lobby == 5
        assert reg.opposition.salience == 5


class TestStaticFetcherIntegration:
    """Integration tests for static fetcher with calculator."""

    def test_calculate_score_from_static_data(self):
        """Test calculating SILO score from static fetcher data."""
        from silo.services.calculator import SILOCalculator

        fetcher = StaticDataFetcher(data={
            "regulations": {
                "Sugar Program": {
                    "total_annual_cost": 3_000_000_000,
                    "num_beneficiaries": 4_500,
                    "num_cost_bearers": 330_000_000,
                    "leverage": {"lobby": 6, "size": 10, "revolving_door": 8, "geographic_concentration": 8},
                    "opposition": {"organization": 1, "lobby": 1, "salience": 1.5, "preexisting_infrastructure": 1},
                }
            }
        })

        calculator = SILOCalculator()
        reg = fetcher.get_regulation("Sugar Program")
        score = calculator.calculate(reg)

        assert score.classification == FavorismClassification.CERTAIN_CAPTURE
        assert score.favoritism_index > 100_000
