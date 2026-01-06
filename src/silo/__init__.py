"""SILO Framework: A Quantitative Model for Identifying Rent-Seeking Regulation."""

from silo.domain.models import (
    Regulation,
    SILOScore,
    LeverageComponents,
    OppositionComponents,
    FavorismClassification,
    SILOThresholds,
    LeverageWeights,
    OppositionWeights,
)
from silo.services.calculator import SILOCalculator
from silo.container.container import Container, create_container_from_config, create_simple_container
from silo.data_sources.config import load_config, load_config_from_string, DataSourceConfig
from silo.data_sources.static import StaticDataFetcher

__version__ = "0.1.0"

__all__ = [
    # Domain models
    "Regulation",
    "SILOScore",
    "LeverageComponents",
    "OppositionComponents",
    "FavorismClassification",
    # Constants
    "SILOThresholds",
    "LeverageWeights",
    "OppositionWeights",
    # Services
    "SILOCalculator",
    # IoC Container
    "Container",
    "create_container_from_config",
    "create_simple_container",
    # Configuration
    "load_config",
    "load_config_from_string",
    "DataSourceConfig",
    # Data fetchers
    "StaticDataFetcher",
]
