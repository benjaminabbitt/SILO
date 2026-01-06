"""NewsAPI fetcher implementation for media salience measurement."""

from datetime import date
from typing import Any, Optional

from silo.services.interfaces import HttpClient, IdentifiedHttpClient


class NewsApiFetcher:
    """
    Fetcher for news data from NewsAPI.org.

    API key required: https://newsapi.org/register

    Used to measure media salience (O_salience) for the SILO model.

    Data sources:
    - /v2/everything - Search all articles
    - /v2/top-headlines - Top headlines by country/category
    - /v2/top-headlines/sources - Available sources
    """

    DEFAULT_BASE_URL = "https://newsapi.org/v2/"

    # Category constants for headlines
    CATEGORY_BUSINESS = "business"
    CATEGORY_ENTERTAINMENT = "entertainment"
    CATEGORY_GENERAL = "general"
    CATEGORY_HEALTH = "health"
    CATEGORY_SCIENCE = "science"
    CATEGORY_SPORTS = "sports"
    CATEGORY_TECHNOLOGY = "technology"

    # Sort options
    SORT_RELEVANCY = "relevancy"
    SORT_POPULARITY = "popularity"
    SORT_PUBLISHED_AT = "publishedAt"

    def __init__(self, http_client: HttpClient):
        """
        Initialize NewsAPI fetcher with injected HTTP client.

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
    ) -> "NewsApiFetcher":
        """
        Factory method to create fetcher with default HTTP client.

        Args:
            api_key: NewsAPI API key (required)
            base_url: API base URL
            timeout: Request timeout

        Returns:
            Configured NewsApiFetcher instance
        """
        http_client = IdentifiedHttpClient(
            base_url=base_url,
            api_key=api_key,
            api_key_header="X-Api-Key",
            user_agent="SILO-Framework/0.1.0 (NewsAPI Fetcher)",
            timeout=timeout,
        )
        return cls(http_client=http_client)

    async def close(self) -> None:
        """Close the HTTP client."""
        await self._client.close()

    async def health_check(self) -> bool:
        """Check if NewsAPI is available."""
        try:
            response = await self._client.get("top-headlines/sources")
            return response.status_code == 200
        except Exception:
            return False

    async def search_everything(
        self,
        query: str,
        from_date: Optional[date] = None,
        to_date: Optional[date] = None,
        sources: Optional[str] = None,
        domains: Optional[str] = None,
        sort_by: str = SORT_RELEVANCY,
        page_size: int = 20,
        page: int = 1,
    ) -> list[dict[str, Any]]:
        """
        Search all articles matching a query.

        Args:
            query: Search query (required)
            from_date: Oldest article date
            to_date: Newest article date
            sources: Comma-separated source IDs
            domains: Comma-separated domains to restrict
            sort_by: Sort order (relevancy, popularity, publishedAt)
            page_size: Results per page (max 100)
            page: Page number

        Returns:
            List of articles
        """
        params: dict[str, Any] = {
            "q": query,
            "sortBy": sort_by,
            "pageSize": page_size,
            "page": page,
        }

        if from_date:
            params["from"] = from_date.isoformat()
        if to_date:
            params["to"] = to_date.isoformat()
        if sources:
            params["sources"] = sources
        if domains:
            params["domains"] = domains

        response = await self._client.get("everything", params=params)
        response.raise_for_status()
        data = response.json()

        return data.get("articles", [])

    async def get_top_headlines(
        self,
        country: Optional[str] = None,
        category: Optional[str] = None,
        sources: Optional[str] = None,
        query: Optional[str] = None,
        page_size: int = 20,
        page: int = 1,
    ) -> list[dict[str, Any]]:
        """
        Get top headlines.

        Note: Cannot mix 'sources' with 'country' or 'category'.

        Args:
            country: 2-letter country code (e.g., "us")
            category: Category filter
            sources: Comma-separated source IDs
            query: Search keywords in title
            page_size: Results per page (max 100)
            page: Page number

        Returns:
            List of headline articles
        """
        params: dict[str, Any] = {
            "pageSize": page_size,
            "page": page,
        }

        if country:
            params["country"] = country
        if category:
            params["category"] = category
        if sources:
            params["sources"] = sources
        if query:
            params["q"] = query

        response = await self._client.get("top-headlines", params=params)
        response.raise_for_status()
        data = response.json()

        return data.get("articles", [])

    async def count_articles(
        self,
        query: str,
        from_date: Optional[date] = None,
        to_date: Optional[date] = None,
    ) -> int:
        """
        Count total articles matching a query.

        Args:
            query: Search query
            from_date: Oldest article date
            to_date: Newest article date

        Returns:
            Total number of matching articles
        """
        params: dict[str, Any] = {
            "q": query,
            "pageSize": 1,  # Minimize data transfer
        }

        if from_date:
            params["from"] = from_date.isoformat()
        if to_date:
            params["to"] = to_date.isoformat()

        response = await self._client.get("everything", params=params)
        response.raise_for_status()
        data = response.json()

        return data.get("totalResults", 0)

    async def get_media_salience(
        self,
        topic: str,
        baseline_topic: str = "news",
        from_date: Optional[date] = None,
        to_date: Optional[date] = None,
    ) -> float:
        """
        Calculate media salience for a topic.

        Measures how much coverage a topic gets relative to baseline
        general news coverage. Used for O_salience in SILO model.

        Args:
            topic: Topic to measure salience for
            baseline_topic: Baseline comparison topic
            from_date: Start date for measurement
            to_date: End date for measurement

        Returns:
            Salience as percentage (0-100)
        """
        try:
            # Get topic article count
            topic_count = await self.count_articles(topic, from_date, to_date)

            # Get baseline article count
            baseline_count = await self.count_articles(baseline_topic, from_date, to_date)

            if baseline_count == 0:
                return 0.0

            # Calculate salience as percentage of baseline
            return (topic_count / baseline_count) * 100

        except Exception:
            return 0.0

    async def get_sources(
        self,
        category: Optional[str] = None,
        language: Optional[str] = None,
        country: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """
        Get available news sources.

        Args:
            category: Category filter
            language: 2-letter language code
            country: 2-letter country code

        Returns:
            List of source information
        """
        params: dict[str, Any] = {}

        if category:
            params["category"] = category
        if language:
            params["language"] = language
        if country:
            params["country"] = country

        response = await self._client.get("top-headlines/sources", params=params)
        response.raise_for_status()
        data = response.json()

        return data.get("sources", [])
