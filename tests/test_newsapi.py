"""Tests for NewsAPI fetcher."""

import pytest
from unittest.mock import AsyncMock, MagicMock
from datetime import date

from silo.data_sources.newsapi import NewsApiFetcher


class TestNewsApiFetcher:
    """Test NewsAPI fetcher with mocked HTTP client."""

    @pytest.fixture
    def mock_http_client(self):
        """Create a mock HTTP client."""
        mock = AsyncMock()
        mock.close = AsyncMock()
        return mock

    def test_init_with_injected_client(self, mock_http_client):
        """Test initialization with injected HTTP client."""
        fetcher = NewsApiFetcher(http_client=mock_http_client)
        assert fetcher._client is mock_http_client

    def test_factory_creates_default_client(self):
        """Test factory method creates properly configured fetcher."""
        fetcher = NewsApiFetcher.create(api_key="test_key")
        assert fetcher._client is not None

    @pytest.mark.asyncio
    async def test_search_everything(self, mock_http_client):
        """Test searching all articles."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "status": "ok",
            "totalResults": 100,
            "articles": [
                {
                    "source": {"id": "reuters", "name": "Reuters"},
                    "author": "John Doe",
                    "title": "New Regulation Announced",
                    "description": "Government announces new regulation...",
                    "url": "https://example.com/article1",
                    "publishedAt": "2023-06-15T10:00:00Z",
                },
                {
                    "source": {"id": "bbc-news", "name": "BBC News"},
                    "author": "Jane Smith",
                    "title": "Industry Responds to Rule",
                    "description": "Industry leaders respond...",
                    "url": "https://example.com/article2",
                    "publishedAt": "2023-06-14T09:00:00Z",
                },
            ],
        }
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = NewsApiFetcher(http_client=mock_http_client)
        results = await fetcher.search_everything("regulation")

        assert len(results) == 2
        assert results[0]["title"] == "New Regulation Announced"
        mock_http_client.get.assert_called_once()

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_search_everything_with_date_range(self, mock_http_client):
        """Test searching with date range."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "status": "ok",
            "totalResults": 50,
            "articles": [],
        }
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = NewsApiFetcher(http_client=mock_http_client)
        await fetcher.search_everything(
            query="regulation",
            from_date=date(2023, 1, 1),
            to_date=date(2023, 6, 30),
        )

        call_args = mock_http_client.get.call_args
        params = call_args.kwargs.get("params") or call_args[1].get("params")
        assert params["from"] == "2023-01-01"
        assert params["to"] == "2023-06-30"

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_get_top_headlines(self, mock_http_client):
        """Test fetching top headlines."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "status": "ok",
            "totalResults": 10,
            "articles": [
                {
                    "title": "Breaking: New Policy",
                    "source": {"name": "CNN"},
                },
            ],
        }
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = NewsApiFetcher(http_client=mock_http_client)
        results = await fetcher.get_top_headlines(country="us")

        assert len(results) == 1
        mock_http_client.get.assert_called_once()

        # Verify endpoint and country param
        call_args = mock_http_client.get.call_args
        assert "top-headlines" in call_args[0][0]
        params = call_args.kwargs.get("params") or call_args[1].get("params")
        assert params["country"] == "us"

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_get_top_headlines_by_category(self, mock_http_client):
        """Test fetching headlines by category."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "status": "ok",
            "totalResults": 20,
            "articles": [{"title": "Business News"}],
        }
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = NewsApiFetcher(http_client=mock_http_client)
        await fetcher.get_top_headlines(country="us", category="business")

        call_args = mock_http_client.get.call_args
        params = call_args.kwargs.get("params") or call_args[1].get("params")
        assert params["category"] == "business"

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_count_articles(self, mock_http_client):
        """Test counting articles for a query."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "status": "ok",
            "totalResults": 1500,
            "articles": [],
        }
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = NewsApiFetcher(http_client=mock_http_client)
        count = await fetcher.count_articles("climate change")

        assert count == 1500

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_get_media_salience(self, mock_http_client):
        """Test calculating media salience score."""
        # First call for topic
        topic_response = MagicMock()
        topic_response.status_code = 200
        topic_response.json.return_value = {
            "status": "ok",
            "totalResults": 500,
            "articles": [],
        }
        topic_response.raise_for_status = MagicMock()

        # Second call for baseline
        baseline_response = MagicMock()
        baseline_response.status_code = 200
        baseline_response.json.return_value = {
            "status": "ok",
            "totalResults": 10000,
            "articles": [],
        }
        baseline_response.raise_for_status = MagicMock()

        mock_http_client.get.side_effect = [topic_response, baseline_response]

        fetcher = NewsApiFetcher(http_client=mock_http_client)
        salience = await fetcher.get_media_salience("environmental regulation")

        # 500 / 10000 = 0.05 = 5%
        assert salience == pytest.approx(5.0, rel=0.01)
        assert mock_http_client.get.call_count == 2

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_get_media_salience_zero_baseline(self, mock_http_client):
        """Test media salience with zero baseline returns 0."""
        topic_response = MagicMock()
        topic_response.status_code = 200
        topic_response.json.return_value = {"status": "ok", "totalResults": 100, "articles": []}
        topic_response.raise_for_status = MagicMock()

        baseline_response = MagicMock()
        baseline_response.status_code = 200
        baseline_response.json.return_value = {"status": "ok", "totalResults": 0, "articles": []}
        baseline_response.raise_for_status = MagicMock()

        mock_http_client.get.side_effect = [topic_response, baseline_response]

        fetcher = NewsApiFetcher(http_client=mock_http_client)
        salience = await fetcher.get_media_salience("obscure topic")

        assert salience == 0.0

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_get_sources(self, mock_http_client):
        """Test fetching available sources."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "status": "ok",
            "sources": [
                {"id": "reuters", "name": "Reuters", "category": "general"},
                {"id": "bbc-news", "name": "BBC News", "category": "general"},
            ],
        }
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = NewsApiFetcher(http_client=mock_http_client)
        sources = await fetcher.get_sources()

        assert len(sources) == 2
        assert sources[0]["id"] == "reuters"

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_health_check_success(self, mock_http_client):
        """Test health check returns True when API is available."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"status": "ok", "sources": []}
        mock_http_client.get.return_value = mock_response

        fetcher = NewsApiFetcher(http_client=mock_http_client)
        is_healthy = await fetcher.health_check()

        assert is_healthy is True

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_health_check_failure(self, mock_http_client):
        """Test health check returns False when API fails."""
        mock_http_client.get.side_effect = Exception("Connection error")

        fetcher = NewsApiFetcher(http_client=mock_http_client)
        is_healthy = await fetcher.health_check()

        assert is_healthy is False

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_close_delegates_to_client(self, mock_http_client):
        """Test close() delegates to HTTP client."""
        fetcher = NewsApiFetcher(http_client=mock_http_client)
        await fetcher.close()

        mock_http_client.close.assert_called_once()
