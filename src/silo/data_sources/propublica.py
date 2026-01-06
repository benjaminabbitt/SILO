"""ProPublica Nonprofit Explorer API fetcher implementation."""

from typing import Any, Optional

from silo.services.interfaces import HttpClient, IdentifiedHttpClient


class ProPublicaFetcher:
    """
    Fetcher for nonprofit data from ProPublica Nonprofit Explorer.

    Uses IRS 990 data to measure opposition organization capacity (O_org).
    No API key required.

    Data sources:
    - Organization search and details
    - IRS 990 filings data
    - Asset and revenue information
    """

    DEFAULT_BASE_URL = "https://projects.propublica.org/nonprofits/api/v2/"

    def __init__(self, http_client: HttpClient):
        """
        Initialize ProPublica fetcher with injected HTTP client.

        Args:
            http_client: HTTP client for making requests (IoC)
        """
        self._client = http_client

    @classmethod
    def create(
        cls,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 30.0,
    ) -> "ProPublicaFetcher":
        """
        Factory method to create fetcher with default HTTP client.

        No API key required for ProPublica Nonprofit Explorer.

        Args:
            base_url: API base URL
            timeout: Request timeout

        Returns:
            Configured ProPublicaFetcher instance
        """
        http_client = IdentifiedHttpClient(
            base_url=base_url,
            user_agent="SILO-Framework/0.1.0 (ProPublica Nonprofit Explorer Fetcher)",
            timeout=timeout,
        )
        return cls(http_client=http_client)

    async def close(self) -> None:
        """Close the HTTP client."""
        await self._client.close()

    async def health_check(self) -> bool:
        """Check if ProPublica API is available."""
        try:
            response = await self._client.get("search.json", params={"q": "test"})
            return response.status_code == 200
        except Exception:
            return False

    async def search_nonprofits(
        self,
        query: str,
        state: Optional[str] = None,
        ntee_code: Optional[str] = None,
        page: int = 0,
    ) -> list[dict[str, Any]]:
        """
        Search for nonprofits by name or keyword.

        Args:
            query: Search query
            state: Optional state filter (2-letter code)
            ntee_code: Optional NTEE classification code
            page: Page number (0-indexed)

        Returns:
            List of organization results
        """
        params: dict[str, Any] = {"q": query, "page": page}

        if state:
            params["state[id]"] = state
        if ntee_code:
            params["ntee[id]"] = ntee_code

        response = await self._client.get("search.json", params=params)
        response.raise_for_status()
        data = response.json()

        return data.get("organizations", [])

    async def get_organization(self, ein: str) -> dict[str, Any]:
        """
        Get detailed organization information by EIN.

        Args:
            ein: Employer Identification Number (9 digits, no dashes)

        Returns:
            Organization details including filings data
        """
        # Remove dashes if present
        ein = ein.replace("-", "")

        response = await self._client.get(f"organizations/{ein}.json")
        response.raise_for_status()
        return response.json()

    async def get_organization_assets(self, ein: str) -> int:
        """
        Get total assets for an organization.

        Args:
            ein: Employer Identification Number

        Returns:
            Total assets in dollars
        """
        try:
            data = await self.get_organization(ein)

            # Try org-level asset amount first
            org = data.get("organization", {})
            asset_amount = org.get("asset_amount", 0)

            if asset_amount and asset_amount > 0:
                return int(asset_amount)

            # Fall back to most recent filing
            filings = data.get("filings_with_data", [])
            if filings:
                # Filings are typically ordered by year descending
                most_recent = filings[0]
                return int(most_recent.get("totassetsend", 0))

            return 0
        except Exception:
            return 0

    async def get_industry_nonprofit_count(self, ntee_code: str) -> int:
        """
        Get count of nonprofits by NTEE classification code.

        NTEE codes indicate nonprofit type/industry:
        - Q: International, Foreign Affairs
        - E: Health Care
        - B: Education
        - etc.

        Args:
            ntee_code: NTEE classification code

        Returns:
            Number of nonprofits in that category
        """
        try:
            params = {"ntee[id]": ntee_code, "page": 0}
            response = await self._client.get("search.json", params=params)
            response.raise_for_status()
            data = response.json()

            return data.get("total_results", 0)
        except Exception:
            return 0

    async def get_industry_aggregated_assets(
        self,
        ntee_code: str,
        limit: int = 100,
    ) -> int:
        """
        Get aggregated assets for nonprofits in an industry.

        Useful for measuring opposition organization capacity.

        Args:
            ntee_code: NTEE classification code
            limit: Maximum number of organizations to sample

        Returns:
            Total aggregated assets in dollars
        """
        try:
            # Search for organizations in this category
            params: dict[str, Any] = {"ntee[id]": ntee_code, "page": 0}
            response = await self._client.get("search.json", params=params)
            response.raise_for_status()
            data = response.json()

            organizations = data.get("organizations", [])[:limit]

            total_assets = 0
            for org in organizations:
                ein = org.get("ein")
                if ein:
                    assets = await self.get_organization_assets(ein)
                    total_assets += assets

            return total_assets
        except Exception:
            return 0
