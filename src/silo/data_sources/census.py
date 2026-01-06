"""Census Bureau data fetcher implementation."""

from typing import Any, Optional

from silo.services.interfaces import CensusDataFetcher as CensusDataFetcherInterface
from silo.services.interfaces import HttpClient, IdentifiedHttpClient


class CensusFetcher(CensusDataFetcherInterface):
    """
    Fetcher for data from Census Bureau APIs.

    Data sources:
    - Population estimates
    - County Business Patterns (industry counts)
    - Geographic data for concentration calculations
    """

    DEFAULT_BASE_URL = "https://api.census.gov/data/"

    def __init__(self, http_client: HttpClient):
        """
        Initialize Census fetcher with injected HTTP client.

        Args:
            http_client: HTTP client for making requests (IoC)
        """
        self._client = http_client

    @classmethod
    def create(
        cls,
        api_key: Optional[str] = None,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 60.0,
    ) -> "CensusFetcher":
        """
        Factory method to create fetcher with default HTTP client.

        Args:
            api_key: Census API key (optional but recommended)
            base_url: API base URL
            timeout: Request timeout

        Returns:
            Configured CensusFetcher instance
        """
        http_client = IdentifiedHttpClient(
            base_url=base_url,
            api_key=api_key,
            api_key_param="key",
            user_agent="SILO-Framework/0.1.0 (Census Data Fetcher)",
            timeout=timeout,
        )
        return cls(http_client=http_client)

    async def close(self) -> None:
        """Close the HTTP client."""
        await self._client.close()

    async def fetch(self, identifier: str, **kwargs: Any) -> dict[str, Any]:
        """
        Fetch raw data from Census API.

        Args:
            identifier: Endpoint path (e.g., "2022/pep/population")
            **kwargs: Query parameters

        Returns:
            Raw API response data
        """
        response = await self._client.get(identifier, params=kwargs)
        response.raise_for_status()
        return response.json()

    async def health_check(self) -> bool:
        """Check if Census API is available."""
        try:
            response = await self._client.get("")
            return response.status_code in (200, 404)  # 404 = no endpoint but API is up
        except Exception:
            return False

    async def get_population(self, region: str = "US") -> int:
        """
        Get population count.

        Args:
            region: Region identifier (2015-2025: US total)

        Returns:
            Population count
        """
        try:
            # Use Population Estimates Program
            params = {"get": "POP", "for": "us:*"}

            if region != "US":
                params["for"] = f"state:{region}"

            data = await self.fetch("2023/pep/population", **params)

            # Census returns header + data rows
            if len(data) > 1:
                return int(data[1][0])

            return 0
        except Exception:
            # Fallback to known US population
            return 330_000_000

    async def get_business_count(self, industry_code: str, region: Optional[str] = None) -> int:
        """
        Get count of businesses in an industry from County Business Patterns.

        Args:
            industry_code: NAICS code
            region: Optional geographic filter (state FIPS)

        Returns:
            Number of businesses (establishments)
        """
        try:
            params = {
                "get": "ESTAB",
                "NAICS2017": industry_code,
            }

            if region:
                params["for"] = f"state:{region}"
            else:
                params["for"] = "us:*"

            data = await self.fetch("2021/cbp", **params)

            if len(data) > 1:
                return int(data[1][0])

            return 0
        except Exception:
            return 0

    async def get_geographic_concentration(self, industry_code: str) -> float:
        """
        Calculate geographic concentration (HHI) of an industry.

        Uses state-level County Business Patterns data to calculate
        Herfindahl-Hirschman Index.

        Args:
            industry_code: NAICS code

        Returns:
            HHI (0-10000, higher = more concentrated)
        """
        try:
            params = {
                "get": "ESTAB",
                "NAICS2017": industry_code,
                "for": "state:*",
            }

            data = await self.fetch("2021/cbp", **params)

            if len(data) <= 1:
                return 0.0

            # Calculate HHI from state shares
            establishments = []
            for row in data[1:]:  # Skip header
                try:
                    establishments.append(int(row[0]))
                except (ValueError, IndexError):
                    continue

            if not establishments:
                return 0.0

            total = sum(establishments)
            if total == 0:
                return 0.0

            # HHI = sum of squared market shares (as percentages)
            hhi = sum((est / total * 100) ** 2 for est in establishments)
            return hhi

        except Exception:
            return 0.0
