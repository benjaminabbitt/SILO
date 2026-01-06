"""GovInfo API (GPO) fetcher implementation."""

from datetime import date
from typing import Any, Optional

from silo.services.interfaces import HttpClient, IdentifiedHttpClient


class GovInfoFetcher:
    """
    Fetcher for government publications from GovInfo (GPO).

    API key required from api.data.gov

    Data sources:
    - Congressional bills text
    - Public laws
    - Federal Register
    - Code of Federal Regulations
    """

    DEFAULT_BASE_URL = "https://api.govinfo.gov/"

    # Collection codes
    COLLECTION_BILLS = "BILLS"
    COLLECTION_PLAW = "PLAW"  # Public Laws
    COLLECTION_CFR = "CFR"    # Code of Federal Regulations
    COLLECTION_FR = "FR"      # Federal Register
    COLLECTION_STATUTE = "STATUTE"
    COLLECTION_COMPS = "COMPS"  # Compiled Statutes

    def __init__(self, http_client: HttpClient):
        """
        Initialize GovInfo fetcher with injected HTTP client.

        Args:
            http_client: HTTP client for making requests (IoC)
        """
        self._client = http_client

    @classmethod
    def create(
        cls,
        api_key: str,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 60.0,
    ) -> "GovInfoFetcher":
        """
        Factory method to create fetcher with default HTTP client.

        Args:
            api_key: api.data.gov API key (required)
            base_url: API base URL
            timeout: Request timeout

        Returns:
            Configured GovInfoFetcher instance
        """
        http_client = IdentifiedHttpClient(
            base_url=base_url,
            api_key=api_key,
            api_key_header="X-Api-Key",
            user_agent="SILO-Framework/0.1.0 (GovInfo Fetcher)",
            timeout=timeout,
        )
        return cls(http_client=http_client)

    async def close(self) -> None:
        """Close the HTTP client."""
        await self._client.close()

    async def health_check(self) -> bool:
        """Check if GovInfo API is available."""
        try:
            response = await self._client.get("collections")
            return response.status_code == 200
        except Exception:
            return False

    async def get_collections(self) -> list[dict[str, Any]]:
        """
        Get list of available collections.

        Returns:
            List of collection metadata
        """
        response = await self._client.get("collections")
        response.raise_for_status()
        data = response.json()

        return data.get("collections", [])

    async def search_collection(
        self,
        collection: str,
        query: Optional[str] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        page_size: int = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """
        Search within a collection.

        Args:
            collection: Collection code (BILLS, PLAW, CFR, FR, etc.)
            query: Search query
            start_date: Start date for date range filter
            end_date: End date for date range filter
            page_size: Results per page (max 1000)
            offset: Offset for pagination

        Returns:
            List of package results
        """
        params: dict[str, Any] = {
            "pageSize": page_size,
            "offset": offset,
        }

        if query:
            params["query"] = query
        if start_date:
            params["publishDateStart"] = start_date.isoformat()
        if end_date:
            params["publishDateEnd"] = end_date.isoformat()

        response = await self._client.get(f"collections/{collection}", params=params)
        response.raise_for_status()
        data = response.json()

        return data.get("packages", [])

    async def get_package(self, package_id: str) -> dict[str, Any]:
        """
        Get detailed package information by ID.

        Args:
            package_id: Package identifier (e.g., "BILLS-118hr1ih")

        Returns:
            Package details including download links
        """
        response = await self._client.get(f"packages/{package_id}/summary")
        response.raise_for_status()
        return response.json()

    async def get_bill_text(self, package_id: str) -> str:
        """
        Get bill text content.

        Args:
            package_id: Bill package ID (e.g., "BILLS-118hr1ih")

        Returns:
            Plain text content of the bill
        """
        # First get package info to find download link
        package = await self.get_package(package_id)

        download = package.get("download", {})
        txt_link = download.get("txtLink")

        if not txt_link:
            return ""

        # Fetch the text content
        response = await self._client.get(txt_link)
        response.raise_for_status()
        return response.text

    async def search_bills_by_congress(
        self,
        congress: int,
        doc_class: Optional[str] = None,
        page_size: int = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """
        Search bills by congress number.

        Args:
            congress: Congress number (e.g., 118)
            doc_class: Document class filter (hr, s, hjres, sjres, etc.)
            page_size: Results per page
            offset: Offset for pagination

        Returns:
            List of bill packages
        """
        params: dict[str, Any] = {
            "congress": str(congress),
            "pageSize": page_size,
            "offset": offset,
        }

        if doc_class:
            params["docClass"] = doc_class

        response = await self._client.get(f"collections/{self.COLLECTION_BILLS}", params=params)
        response.raise_for_status()
        data = response.json()

        return data.get("packages", [])

    async def get_public_laws(
        self,
        congress: int,
        page_size: int = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """
        Get public laws for a congress.

        Args:
            congress: Congress number (e.g., 118)
            page_size: Results per page
            offset: Offset for pagination

        Returns:
            List of public law packages
        """
        params: dict[str, Any] = {
            "congress": str(congress),
            "pageSize": page_size,
            "offset": offset,
        }

        response = await self._client.get(f"collections/{self.COLLECTION_PLAW}", params=params)
        response.raise_for_status()
        data = response.json()

        return data.get("packages", [])

    async def get_cfr_titles(self) -> list[dict[str, Any]]:
        """
        Get Code of Federal Regulations titles.

        Returns:
            List of CFR titles
        """
        response = await self._client.get(f"collections/{self.COLLECTION_CFR}")
        response.raise_for_status()
        data = response.json()

        return data.get("packages", [])

    async def search_cfr(
        self,
        title: Optional[int] = None,
        query: Optional[str] = None,
        page_size: int = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """
        Search Code of Federal Regulations.

        Args:
            title: CFR title number
            query: Search query
            page_size: Results per page
            offset: Offset for pagination

        Returns:
            List of CFR section packages
        """
        params: dict[str, Any] = {
            "pageSize": page_size,
            "offset": offset,
        }

        if title:
            params["title"] = str(title)
        if query:
            params["query"] = query

        response = await self._client.get(f"collections/{self.COLLECTION_CFR}", params=params)
        response.raise_for_status()
        data = response.json()

        return data.get("packages", [])
