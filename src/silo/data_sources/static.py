"""Static/cached data fetcher for pre-loaded or file-based data."""

from pathlib import Path
from typing import Any, Optional
import yaml

from silo.services.interfaces import DataFetcher
from silo.domain.models import Regulation, LeverageComponents, OppositionComponents


class StaticDataFetcher(DataFetcher):
    """
    Fetcher for static/cached data loaded from YAML files.

    Useful for:
    - Pre-researched regulation data
    - Testing and development
    - Offline analysis
    """

    def __init__(self, data: Optional[dict[str, Any]] = None, file_path: Optional[str] = None):
        """
        Initialize static data fetcher.

        Args:
            data: Pre-loaded data dictionary
            file_path: Path to YAML file containing data
        """
        self._data: dict[str, Any] = data or {}

        if file_path:
            self._load_from_file(file_path)

    def _load_from_file(self, file_path: str) -> None:
        """Load data from a YAML file."""
        path = Path(file_path)
        if path.exists():
            with open(path) as f:
                loaded = yaml.safe_load(f)
                if loaded:
                    self._data.update(loaded)

    async def fetch(self, identifier: str, **kwargs: Any) -> dict[str, Any]:
        """
        Fetch data for a given identifier from static data.

        Args:
            identifier: The key to look up in the data

        Returns:
            Dictionary containing the data for that key
        """
        return self._data.get(identifier, {})

    async def health_check(self) -> bool:
        """Static data is always available."""
        return True

    def get_regulation(self, name: str) -> Optional[Regulation]:
        """
        Get a pre-defined regulation by name.

        Args:
            name: Name of the regulation

        Returns:
            Regulation instance if found
        """
        regulations = self._data.get("regulations", {})
        reg_data = regulations.get(name)

        if not reg_data:
            return None

        return self._parse_regulation(name, reg_data)

    def get_all_regulations(self) -> list[Regulation]:
        """
        Get all pre-defined regulations.

        Returns:
            List of Regulation instances
        """
        regulations = self._data.get("regulations", {})
        return [
            self._parse_regulation(name, data)
            for name, data in regulations.items()
        ]

    def _parse_regulation(self, name: str, data: dict[str, Any]) -> Regulation:
        """Parse regulation data from dictionary."""
        leverage_data = data.get("leverage", {})
        opposition_data = data.get("opposition", {})

        return Regulation(
            name=name,
            description=data.get("description"),
            total_annual_cost=data["total_annual_cost"],
            num_beneficiaries=data["num_beneficiaries"],
            num_cost_bearers=data["num_cost_bearers"],
            leverage=LeverageComponents(
                lobby=leverage_data.get("lobby", 5),
                size=leverage_data.get("size", 5),
                revolving_door=leverage_data.get("revolving_door", 5),
                geographic_concentration=leverage_data.get("geographic_concentration", 5),
            ),
            opposition=OppositionComponents(
                organization=opposition_data.get("organization", 5),
                lobby=opposition_data.get("lobby", 5),
                salience=opposition_data.get("salience", 5),
                preexisting_infrastructure=opposition_data.get("preexisting_infrastructure", 5),
            ),
        )

    def add_regulation(self, name: str, data: dict[str, Any]) -> None:
        """
        Add a regulation to the static data.

        Args:
            name: Name of the regulation
            data: Regulation data dictionary
        """
        if "regulations" not in self._data:
            self._data["regulations"] = {}
        self._data["regulations"][name] = data

    def save_to_file(self, file_path: str) -> None:
        """
        Save current data to a YAML file.

        Args:
            file_path: Path to save the data
        """
        path = Path(file_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w") as f:
            yaml.dump(self._data, f, default_flow_style=False)
