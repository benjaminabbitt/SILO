"""Configuration loader for data sources via YAML."""

from pathlib import Path
from typing import Any, Optional
import yaml
from pydantic import BaseModel, Field


class APIConfig(BaseModel):
    """Configuration for an API data source."""

    base_url: str
    api_key: Optional[str] = None
    timeout: int = 30
    rate_limit: Optional[float] = None  # requests per second


class StaticDataConfig(BaseModel):
    """Configuration for static/cached data."""

    file_path: Optional[str] = None
    data: Optional[dict[str, Any]] = None


class RegulationSourceConfig(BaseModel):
    """Configuration for a regulation data source."""

    name: str
    type: str = Field(description="Type: 'static', 'api', 'file'")
    config: dict[str, Any] = Field(default_factory=dict)


class DataSourceConfig(BaseModel):
    """Root configuration for all data sources."""

    opensecrets: Optional[APIConfig] = None
    census: Optional[APIConfig] = None
    gao: Optional[APIConfig] = None
    regulations: list[RegulationSourceConfig] = Field(default_factory=list)
    static_data: Optional[StaticDataConfig] = None

    # Regulation definitions can be inline in the YAML
    regulation_definitions: list[dict[str, Any]] = Field(default_factory=list)


def load_config(config_path: str | Path) -> DataSourceConfig:
    """
    Load data source configuration from a YAML file.

    Args:
        config_path: Path to the YAML configuration file

    Returns:
        DataSourceConfig instance

    Raises:
        FileNotFoundError: If config file doesn't exist
        yaml.YAMLError: If YAML is invalid
        ValidationError: If config doesn't match schema
    """
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"Configuration file not found: {path}")

    with open(path) as f:
        raw_config = yaml.safe_load(f)

    return DataSourceConfig.model_validate(raw_config or {})


def load_config_from_string(yaml_content: str) -> DataSourceConfig:
    """
    Load data source configuration from a YAML string.

    Args:
        yaml_content: YAML content as string

    Returns:
        DataSourceConfig instance
    """
    raw_config = yaml.safe_load(yaml_content)
    return DataSourceConfig.model_validate(raw_config or {})
