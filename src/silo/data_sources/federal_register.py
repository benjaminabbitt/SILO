"""Federal Register API fetcher implementation."""

from datetime import date
from typing import Any, Optional

from silo.services.interfaces import HttpClient, IdentifiedHttpClient


class FederalRegisterFetcher:
    """
    Fetcher for regulation data from Federal Register API.

    No API key required.

    Data sources:
    - Final rules and proposed rules
    - Agency information
    - CFR references
    - Regulation text and metadata
    """

    DEFAULT_BASE_URL = "https://www.federalregister.gov/api/v1/"

    # Document type constants
    TYPE_RULE = "RULE"
    TYPE_PROPOSED_RULE = "PRORULE"
    TYPE_NOTICE = "NOTICE"
    TYPE_PRESIDENTIAL_DOCUMENT = "PRESDOCU"

    def __init__(self, http_client: HttpClient):
        """
        Initialize Federal Register fetcher with injected HTTP client.

        Args:
            http_client: HTTP client for making requests (IoC)
        """
        self._client = http_client

    @classmethod
    def create(
        cls,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 30.0,
    ) -> "FederalRegisterFetcher":
        """
        Factory method to create fetcher with default HTTP client.

        No API key required for Federal Register API.

        Args:
            base_url: API base URL
            timeout: Request timeout

        Returns:
            Configured FederalRegisterFetcher instance
        """
        http_client = IdentifiedHttpClient(
            base_url=base_url,
            user_agent="SILO-Framework/0.1.0 (Federal Register Fetcher)",
            timeout=timeout,
        )
        return cls(http_client=http_client)

    async def close(self) -> None:
        """Close the HTTP client."""
        await self._client.close()

    async def health_check(self) -> bool:
        """Check if Federal Register API is available."""
        try:
            response = await self._client.get("agencies")
            return response.status_code == 200
        except Exception:
            return False

    async def search_documents(
        self,
        query: str,
        doc_type: Optional[str] = None,
        agency_slug: Optional[str] = None,
        per_page: int = 20,
        page: int = 1,
    ) -> list[dict[str, Any]]:
        """
        Search for documents in the Federal Register.

        Args:
            query: Search query
            doc_type: Document type filter (RULE, PRORULE, NOTICE, PRESDOCU)
            agency_slug: Agency slug filter
            per_page: Results per page (max 1000)
            page: Page number

        Returns:
            List of document results
        """
        params: dict[str, Any] = {
            "conditions[term]": query,
            "per_page": per_page,
            "page": page,
        }

        if doc_type:
            params["conditions[type][]"] = doc_type
        if agency_slug:
            params["conditions[agencies][]"] = agency_slug

        response = await self._client.get("documents.json", params=params)
        response.raise_for_status()
        data = response.json()

        return data.get("results", [])

    async def get_document(self, document_number: str) -> dict[str, Any]:
        """
        Get detailed document information by document number.

        Args:
            document_number: Federal Register document number (e.g., "2023-12345")

        Returns:
            Document details including full text references
        """
        response = await self._client.get(f"documents/{document_number}.json")
        response.raise_for_status()
        return response.json()

    async def get_rules_by_agency(
        self,
        agency_slug: str,
        per_page: int = 20,
        page: int = 1,
    ) -> list[dict[str, Any]]:
        """
        Get rules issued by a specific agency.

        Args:
            agency_slug: Agency slug (e.g., "environmental-protection-agency")
            per_page: Results per page
            page: Page number

        Returns:
            List of rules
        """
        params: dict[str, Any] = {
            "conditions[agencies][]": agency_slug,
            "conditions[type][]": self.TYPE_RULE,
            "per_page": per_page,
            "page": page,
        }

        response = await self._client.get("documents.json", params=params)
        response.raise_for_status()
        data = response.json()

        return data.get("results", [])

    async def get_rules_by_date_range(
        self,
        start_date: date,
        end_date: date,
        agency_slug: Optional[str] = None,
        per_page: int = 20,
        page: int = 1,
    ) -> list[dict[str, Any]]:
        """
        Get rules within a date range.

        Args:
            start_date: Start date (inclusive)
            end_date: End date (inclusive)
            agency_slug: Optional agency filter
            per_page: Results per page
            page: Page number

        Returns:
            List of rules in date range
        """
        params: dict[str, Any] = {
            "conditions[publication_date][gte]": start_date.isoformat(),
            "conditions[publication_date][lte]": end_date.isoformat(),
            "conditions[type][]": self.TYPE_RULE,
            "per_page": per_page,
            "page": page,
        }

        if agency_slug:
            params["conditions[agencies][]"] = agency_slug

        response = await self._client.get("documents.json", params=params)
        response.raise_for_status()
        data = response.json()

        return data.get("results", [])

    async def get_proposed_rules(
        self,
        agency_slug: Optional[str] = None,
        per_page: int = 20,
        page: int = 1,
    ) -> list[dict[str, Any]]:
        """
        Get proposed rules (NPRMs).

        Args:
            agency_slug: Optional agency filter
            per_page: Results per page
            page: Page number

        Returns:
            List of proposed rules
        """
        params: dict[str, Any] = {
            "conditions[type][]": self.TYPE_PROPOSED_RULE,
            "per_page": per_page,
            "page": page,
        }

        if agency_slug:
            params["conditions[agencies][]"] = agency_slug

        response = await self._client.get("documents.json", params=params)
        response.raise_for_status()
        data = response.json()

        return data.get("results", [])

    async def get_final_rules(
        self,
        agency_slug: Optional[str] = None,
        per_page: int = 20,
        page: int = 1,
    ) -> list[dict[str, Any]]:
        """
        Get final rules.

        Args:
            agency_slug: Optional agency filter
            per_page: Results per page
            page: Page number

        Returns:
            List of final rules
        """
        params: dict[str, Any] = {
            "conditions[type][]": self.TYPE_RULE,
            "per_page": per_page,
            "page": page,
        }

        if agency_slug:
            params["conditions[agencies][]"] = agency_slug

        response = await self._client.get("documents.json", params=params)
        response.raise_for_status()
        data = response.json()

        return data.get("results", [])

    async def count_rules_by_agency(self, agency_slug: str) -> int:
        """
        Count total rules issued by an agency.

        Args:
            agency_slug: Agency slug

        Returns:
            Total number of rules
        """
        params: dict[str, Any] = {
            "conditions[agencies][]": agency_slug,
            "conditions[type][]": self.TYPE_RULE,
            "per_page": 1,
        }

        response = await self._client.get("documents.json", params=params)
        response.raise_for_status()
        data = response.json()

        return data.get("count", 0)

    async def get_agencies(self) -> list[dict[str, Any]]:
        """
        Get list of all agencies.

        Returns:
            List of agency information
        """
        response = await self._client.get("agencies")
        response.raise_for_status()
        return response.json()
