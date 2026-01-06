"""OpenSecrets API data fetcher implementation."""

from typing import Any, Optional

from silo.services.interfaces import LobbyingDataFetcher, HttpClient, IdentifiedHttpClient


class OpenSecretsFetcher(LobbyingDataFetcher):
    """
    Fetcher for lobbying data from OpenSecrets.org.

    Data sources:
    - Lobbying expenditure by industry
    - Revolving door statistics
    """

    DEFAULT_BASE_URL = "https://www.opensecrets.org/api/"

    def __init__(self, http_client: HttpClient):
        """
        Initialize OpenSecrets fetcher with injected HTTP client.

        Args:
            http_client: HTTP client for making requests (IoC)
        """
        self._client = http_client

    @classmethod
    def create(
        cls,
        api_key: str,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 30.0,
    ) -> "OpenSecretsFetcher":
        """
        Factory method to create fetcher with default HTTP client.

        Args:
            api_key: OpenSecrets API key
            base_url: API base URL
            timeout: Request timeout

        Returns:
            Configured OpenSecretsFetcher instance
        """
        http_client = IdentifiedHttpClient(
            base_url=base_url,
            api_key=api_key,
            api_key_param="apikey",
            user_agent="SILO-Framework/0.1.0 (OpenSecrets Data Fetcher)",
            timeout=timeout,
        )
        return cls(http_client=http_client)

    async def close(self) -> None:
        """Close the HTTP client."""
        await self._client.close()

    async def fetch(self, identifier: str, **kwargs: Any) -> dict[str, Any]:
        """
        Fetch raw data for an identifier.

        Args:
            identifier: Industry code or name
            **kwargs: Additional parameters (e.g., year, method)

        Returns:
            Raw API response data
        """
        params = {
            "output": "json",
            "id": identifier,
            **kwargs,
        }

        method = kwargs.get("method", "getOrgs")
        params["method"] = method

        response = await self._client.get("", params=params)
        response.raise_for_status()
        return response.json()

    async def health_check(self) -> bool:
        """Check if OpenSecrets API is available."""
        try:
            response = await self._client.get("", params={"output": "json"})
            return response.status_code in (200, 400)  # 400 = missing params but API is up
        except Exception:
            return False

    async def get_lobbying_expenditure(self, industry: str, year: Optional[int] = None) -> float:
        """
        Get lobbying expenditure for an industry.

        Args:
            industry: Industry identifier or name
            year: Optional year (defaults to most recent)

        Returns:
            Total lobbying expenditure in dollars
        """
        try:
            params = {"method": "indusIndus", "ind": industry}
            if year:
                params["year"] = str(year)

            data = await self.fetch(industry, **params)

            # Parse response - structure depends on API version
            if "response" in data and "industries" in data["response"]:
                industries = data["response"]["industries"]
                if industries:
                    return float(industries[0].get("total", 0))

            return 0.0
        except Exception:
            return 0.0

    async def get_revolving_door_percentage(self, industry: str) -> float:
        """
        Get percentage of lobbyists with prior government employment.

        Args:
            industry: Industry identifier or name

        Returns:
            Percentage (0-100) of lobbyists with government background
        """
        try:
            data = await self.fetch(industry, method="orgSummary")

            if "response" in data:
                org_data = data["response"]
                # Calculate from revolving door counts if available
                total_lobbyists = int(org_data.get("lobbyists", 1))
                revolving = int(org_data.get("revolvingDoor", 0))

                if total_lobbyists > 0:
                    return (revolving / total_lobbyists) * 100

            return 0.0
        except Exception:
            return 0.0
