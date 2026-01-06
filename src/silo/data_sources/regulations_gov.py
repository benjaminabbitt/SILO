"""Regulations.gov API fetcher implementation."""

from datetime import date
from typing import Any, Optional

from silo.services.interfaces import HttpClient, IdentifiedHttpClient


class RegulationsGovFetcher:
    """
    Fetcher for regulatory data from Regulations.gov.

    API key required from api.data.gov (1000 requests/hour limit)

    Data sources:
    - Proposed rules and final rules
    - Public comments
    - Docket information
    - Regulatory documents
    """

    DEFAULT_BASE_URL = "https://api.regulations.gov/v4/"

    # Document type constants
    DOCTYPE_PROPOSED_RULE = "Proposed Rule"
    DOCTYPE_RULE = "Rule"
    DOCTYPE_NOTICE = "Notice"
    DOCTYPE_SUPPORTING = "Supporting & Related Material"
    DOCTYPE_OTHER = "Other"

    # Rate limit configuration
    REQUESTS_PER_HOUR = 1000
    DEFAULT_DELAY = 3.6  # seconds between requests (to stay under 1000/hr)

    def __init__(self, http_client: HttpClient):
        """
        Initialize Regulations.gov fetcher with injected HTTP client.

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
    ) -> "RegulationsGovFetcher":
        """
        Factory method to create fetcher with default HTTP client.

        Args:
            api_key: api.data.gov API key (required)
            base_url: API base URL
            timeout: Request timeout

        Returns:
            Configured RegulationsGovFetcher instance
        """
        http_client = IdentifiedHttpClient(
            base_url=base_url,
            api_key=api_key,
            api_key_header="X-Api-Key",
            user_agent="SILO-Framework/0.1.0 (Regulations.gov Fetcher)",
            timeout=timeout,
        )
        return cls(http_client=http_client)

    async def close(self) -> None:
        """Close the HTTP client."""
        await self._client.close()

    async def health_check(self) -> bool:
        """Check if Regulations.gov API is available."""
        try:
            response = await self._client.get("documents", params={"page[size]": 1})
            return response.status_code == 200
        except Exception:
            return False

    async def search_documents(
        self,
        query: Optional[str] = None,
        agency_id: Optional[str] = None,
        document_type: Optional[str] = None,
        docket_id: Optional[str] = None,
        posted_date_start: Optional[date] = None,
        posted_date_end: Optional[date] = None,
        page_size: int = 25,
        page_number: int = 1,
    ) -> list[dict[str, Any]]:
        """
        Search for regulatory documents.

        Args:
            query: Search query
            agency_id: Agency identifier (EPA, DOE, etc.)
            document_type: Document type filter
            docket_id: Docket ID filter
            posted_date_start: Start of posted date range
            posted_date_end: End of posted date range
            page_size: Results per page (max 250)
            page_number: Page number (1-indexed)

        Returns:
            List of document results
        """
        params: dict[str, Any] = {
            "page[size]": page_size,
            "page[number]": page_number,
        }

        if query:
            params["filter[searchTerm]"] = query
        if agency_id:
            params["filter[agencyId]"] = agency_id
        if document_type:
            params["filter[documentType]"] = document_type
        if docket_id:
            params["filter[docketId]"] = docket_id
        if posted_date_start:
            params["filter[postedDate][ge]"] = posted_date_start.isoformat()
        if posted_date_end:
            params["filter[postedDate][le]"] = posted_date_end.isoformat()

        response = await self._client.get("documents", params=params)
        response.raise_for_status()
        data = response.json()

        return data.get("data", [])

    async def get_document(self, document_id: str) -> dict[str, Any]:
        """
        Get detailed document information by ID.

        Args:
            document_id: Document identifier (e.g., "EPA-HQ-OAR-2023-0001-0001")

        Returns:
            Document details
        """
        response = await self._client.get(f"documents/{document_id}")
        response.raise_for_status()
        data = response.json()

        return data.get("data", {})

    async def get_docket(self, docket_id: str) -> dict[str, Any]:
        """
        Get docket information by ID.

        Args:
            docket_id: Docket identifier (e.g., "EPA-HQ-OAR-2023-0001")

        Returns:
            Docket details
        """
        response = await self._client.get(f"dockets/{docket_id}")
        response.raise_for_status()
        data = response.json()

        return data.get("data", {})

    async def get_comments(
        self,
        document_id: str,
        page_size: int = 25,
        page_number: int = 1,
    ) -> list[dict[str, Any]]:
        """
        Get comments for a document.

        Args:
            document_id: Document ID
            page_size: Results per page
            page_number: Page number

        Returns:
            List of comments
        """
        params: dict[str, Any] = {
            "filter[commentOnId]": document_id,
            "page[size]": page_size,
            "page[number]": page_number,
        }

        response = await self._client.get("comments", params=params)
        response.raise_for_status()
        data = response.json()

        return data.get("data", [])

    async def count_comments(self, document_id: str) -> int:
        """
        Count total comments for a document.

        Useful for measuring public engagement/opposition.

        Args:
            document_id: Document ID

        Returns:
            Total comment count
        """
        params: dict[str, Any] = {
            "filter[commentOnId]": document_id,
            "page[size]": 1,  # Minimize data transfer
        }

        response = await self._client.get("comments", params=params)
        response.raise_for_status()
        data = response.json()

        return data.get("meta", {}).get("totalElements", 0)

    async def get_agencies(self) -> list[dict[str, Any]]:
        """
        Get list of agencies.

        Returns:
            List of agency information
        """
        response = await self._client.get("agencies")
        response.raise_for_status()
        data = response.json()

        return data.get("data", [])

    async def get_open_comment_periods(
        self,
        agency_id: Optional[str] = None,
        page_size: int = 25,
        page_number: int = 1,
    ) -> list[dict[str, Any]]:
        """
        Get documents with open comment periods.

        Useful for identifying active regulatory proceedings.

        Args:
            agency_id: Optional agency filter
            page_size: Results per page
            page_number: Page number

        Returns:
            List of documents with open comment periods
        """
        params: dict[str, Any] = {
            "filter[commentEndDate][ge]": date.today().isoformat(),
            "page[size]": page_size,
            "page[number]": page_number,
        }

        if agency_id:
            params["filter[agencyId]"] = agency_id

        response = await self._client.get("documents", params=params)
        response.raise_for_status()
        data = response.json()

        return data.get("data", [])

    async def get_proposed_rules(
        self,
        agency_id: Optional[str] = None,
        page_size: int = 25,
        page_number: int = 1,
    ) -> list[dict[str, Any]]:
        """
        Get proposed rules.

        Args:
            agency_id: Optional agency filter
            page_size: Results per page
            page_number: Page number

        Returns:
            List of proposed rules
        """
        return await self.search_documents(
            document_type=self.DOCTYPE_PROPOSED_RULE,
            agency_id=agency_id,
            page_size=page_size,
            page_number=page_number,
        )

    async def get_final_rules(
        self,
        agency_id: Optional[str] = None,
        page_size: int = 25,
        page_number: int = 1,
    ) -> list[dict[str, Any]]:
        """
        Get final rules.

        Args:
            agency_id: Optional agency filter
            page_size: Results per page
            page_number: Page number

        Returns:
            List of final rules
        """
        return await self.search_documents(
            document_type=self.DOCTYPE_RULE,
            agency_id=agency_id,
            page_size=page_size,
            page_number=page_number,
        )
