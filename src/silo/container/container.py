"""Dependency injection container using dependency-injector."""

from dependency_injector import containers, providers

from silo.services.calculator import SILOCalculator
from silo.data_sources.config import DataSourceConfig, APIConfig
from silo.data_sources.opensecrets import OpenSecretsFetcher
from silo.data_sources.census import CensusFetcher
from silo.data_sources.static import StaticDataFetcher


class Container(containers.DeclarativeContainer):
    """
    IoC Container for SILO framework.

    Manages dependency injection for all services and data fetchers.
    """

    # Configuration provider
    config = providers.Configuration()

    # Data source configurations
    opensecrets_config = providers.Factory(
        APIConfig,
        base_url=config.opensecrets.base_url.as_(str),
        api_key=config.opensecrets.api_key,
        timeout=config.opensecrets.timeout.as_int(),
    )

    census_config = providers.Factory(
        APIConfig,
        base_url=config.census.base_url.as_(str),
        api_key=config.census.api_key,
        timeout=config.census.timeout.as_int(),
    )

    # Data fetchers (IoC - depend on interfaces, inject implementations)
    opensecrets_fetcher = providers.Singleton(
        OpenSecretsFetcher,
        config=opensecrets_config,
    )

    census_fetcher = providers.Singleton(
        CensusFetcher,
        config=census_config,
    )

    static_fetcher = providers.Singleton(
        StaticDataFetcher,
        data=config.static_data.data,
        file_path=config.static_data.file_path,
    )

    # Services
    calculator = providers.Singleton(SILOCalculator)


def create_container_from_config(config: DataSourceConfig) -> Container:
    """
    Create a configured container from a DataSourceConfig.

    Args:
        config: The data source configuration

    Returns:
        Configured Container instance
    """
    container = Container()

    # Build config dict for the container
    config_dict = {}

    if config.opensecrets:
        config_dict["opensecrets"] = {
            "base_url": config.opensecrets.base_url,
            "api_key": config.opensecrets.api_key,
            "timeout": config.opensecrets.timeout,
        }

    if config.census:
        config_dict["census"] = {
            "base_url": config.census.base_url,
            "api_key": config.census.api_key,
            "timeout": config.census.timeout,
        }

    if config.static_data:
        config_dict["static_data"] = {
            "data": config.static_data.data,
            "file_path": config.static_data.file_path,
        }

    container.config.from_dict(config_dict)
    return container


def create_simple_container(
    static_data: dict | None = None,
    static_file_path: str | None = None,
) -> Container:
    """
    Create a simple container with just static data.

    Args:
        static_data: Pre-loaded data dictionary
        static_file_path: Path to YAML file with static data

    Returns:
        Configured Container instance
    """
    container = Container()
    container.config.from_dict({
        "static_data": {
            "data": static_data,
            "file_path": static_file_path,
        }
    })
    return container
