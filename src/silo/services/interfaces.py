"""Interfaces for data fetching services (IoC principle)."""

from abc import ABC, abstractmethod
from typing import Any, Optional, Protocol, runtime_checkable
import httpx


@runtime_checkable
class HttpClient(Protocol):
    """
    Protocol for HTTP clients (IoC interface).

    Implementations can be:
    - Real HTTP client (httpx.AsyncClient wrapper)
    - Mock client for testing
    - Caching client wrapper
    - Rate-limited client wrapper
    """

    async def get(self, url: str, params: Optional[dict[str, Any]] = None) -> httpx.Response:
        """
        Make a GET request.

        Args:
            url: URL path (may be relative if client has base_url)
            params: Query parameters

        Returns:
            HTTP response
        """
        ...

    async def post(self, url: str, json: Optional[dict[str, Any]] = None) -> httpx.Response:
        """
        Make a POST request.

        Args:
            url: URL path
            json: JSON body

        Returns:
            HTTP response
        """
        ...

    async def close(self) -> None:
        """Close the client and release resources."""
        ...


class IdentifiedHttpClient:
    """
    HTTP client wrapper that identifies itself with User-Agent and API keys.

    This is the standard implementation of HttpClient for production use.
    """

    DEFAULT_USER_AGENT = "SILO-Framework/0.1.0 (https://github.com/your-repo/silo)"

    def __init__(
        self,
        base_url: str,
        api_key: Optional[str] = None,
        api_key_param: str = "api_key",
        api_key_header: Optional[str] = None,
        user_agent: Optional[str] = None,
        timeout: float = 30.0,
        headers: Optional[dict[str, str]] = None,
    ):
        """
        Initialize identified HTTP client.

        Args:
            base_url: Base URL for all requests
            api_key: API key for authentication
            api_key_param: Query parameter name for API key (default: "api_key")
            api_key_header: Header name for API key (alternative to param)
            user_agent: Custom User-Agent string
            timeout: Request timeout in seconds
            headers: Additional headers to include
        """
        self.base_url = base_url
        self.api_key = api_key
        self.api_key_param = api_key_param
        self.api_key_header = api_key_header
        self.user_agent = user_agent or self.DEFAULT_USER_AGENT
        self.timeout = timeout
        self._extra_headers = headers or {}
        self._client: Optional[httpx.AsyncClient] = None

    def _build_headers(self) -> dict[str, str]:
        """Build headers for requests."""
        headers = {
            "User-Agent": self.user_agent,
            "Accept": "application/json",
            **self._extra_headers,
        }
        if self.api_key and self.api_key_header:
            headers[self.api_key_header] = self.api_key
        return headers

    async def _get_client(self) -> httpx.AsyncClient:
        """Get or create the underlying HTTP client."""
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                timeout=self.timeout,
                headers=self._build_headers(),
            )
        return self._client

    def _add_api_key(self, params: Optional[dict[str, Any]]) -> dict[str, Any]:
        """Add API key to params if configured."""
        params = params or {}
        if self.api_key and not self.api_key_header:
            params[self.api_key_param] = self.api_key
        return params

    async def get(self, url: str, params: Optional[dict[str, Any]] = None) -> httpx.Response:
        """Make a GET request."""
        client = await self._get_client()
        params = self._add_api_key(params)
        return await client.get(url, params=params)

    async def post(self, url: str, json: Optional[dict[str, Any]] = None) -> httpx.Response:
        """Make a POST request."""
        client = await self._get_client()
        return await client.post(url, json=json)

    async def close(self) -> None:
        """Close the HTTP client."""
        if self._client:
            await self._client.aclose()
            self._client = None


class DataFetcher(ABC):
    """Base interface for all data fetchers."""

    @abstractmethod
    async def fetch(self, identifier: str, **kwargs: Any) -> dict[str, Any]:
        """
        Fetch data for a given identifier.

        Args:
            identifier: The identifier to fetch data for (e.g., industry code, regulation name)
            **kwargs: Additional parameters specific to the data source

        Returns:
            Dictionary containing the fetched data
        """
        pass

    @abstractmethod
    async def health_check(self) -> bool:
        """Check if the data source is available."""
        pass


class LobbyingDataFetcher(DataFetcher):
    """Interface for fetching lobbying expenditure data (e.g., from OpenSecrets)."""

    @abstractmethod
    async def get_lobbying_expenditure(self, industry: str, year: Optional[int] = None) -> float:
        """
        Get lobbying expenditure for an industry.

        Args:
            industry: Industry identifier or name
            year: Optional year (defaults to most recent)

        Returns:
            Total lobbying expenditure in dollars
        """
        pass

    @abstractmethod
    async def get_revolving_door_percentage(self, industry: str) -> float:
        """
        Get percentage of lobbyists with prior government employment.

        Args:
            industry: Industry identifier or name

        Returns:
            Percentage (0-100) of lobbyists with government background
        """
        pass


class CensusDataFetcher(DataFetcher):
    """Interface for fetching census/demographic data."""

    @abstractmethod
    async def get_population(self, region: str = "US") -> int:
        """
        Get population count.

        Args:
            region: Region identifier (2015-2025: US total)

        Returns:
            Population count
        """
        pass

    @abstractmethod
    async def get_business_count(self, industry_code: str, region: Optional[str] = None) -> int:
        """
        Get count of businesses in an industry (from County Business Patterns).

        Args:
            industry_code: NAICS code
            region: Optional geographic filter

        Returns:
            Number of businesses
        """
        pass

    @abstractmethod
    async def get_geographic_concentration(self, industry_code: str) -> float:
        """
        Calculate geographic concentration (HHI or similar) of an industry.

        Args:
            industry_code: NAICS code

        Returns:
            Concentration score (higher = more concentrated)
        """
        pass


class RegulationDataFetcher(DataFetcher):
    """Interface for fetching regulation-specific data (e.g., from GAO, CBO)."""

    @abstractmethod
    async def get_welfare_estimate(self, regulation_name: str) -> Optional[dict[str, float]]:
        """
        Get welfare/cost estimates for a regulation.

        Args:
            regulation_name: Name or identifier of the regulation

        Returns:
            Dictionary with 'total_cost', 'num_beneficiaries', 'num_cost_bearers' if available
        """
        pass


class OrganizationDataFetcher(DataFetcher):
    """Interface for fetching organization/association data (e.g., from IRS 990)."""

    @abstractmethod
    async def get_organization_budget(self, org_name: str) -> float:
        """
        Get an organization's annual budget.

        Args:
            org_name: Name of the organization

        Returns:
            Annual budget in dollars
        """
        pass

    @abstractmethod
    async def get_trade_association_count(self, industry: str) -> int:
        """
        Count trade associations for an industry.

        Args:
            industry: Industry name or code

        Returns:
            Number of trade associations
        """
        pass
