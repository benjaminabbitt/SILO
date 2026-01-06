"""Tests for HTTP client interfaces and implementations."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
import httpx

from silo.services.interfaces import HttpClient, IdentifiedHttpClient


class TestHttpClientProtocol:
    """Test HttpClient protocol."""

    def test_protocol_is_runtime_checkable(self):
        """Test that HttpClient is a runtime-checkable protocol."""
        # Create a mock that satisfies the protocol
        mock_client = AsyncMock()
        mock_client.get = AsyncMock()
        mock_client.post = AsyncMock()
        mock_client.close = AsyncMock()

        # Should be recognized as implementing the protocol
        assert isinstance(mock_client, HttpClient)


class TestIdentifiedHttpClient:
    """Test IdentifiedHttpClient implementation."""

    def test_init_with_api_key_param(self):
        """Test initialization with API key as query parameter."""
        client = IdentifiedHttpClient(
            base_url="https://api.example.com",
            api_key="test_key",
            api_key_param="apikey",
        )
        assert client.api_key == "test_key"
        assert client.api_key_param == "apikey"
        assert client.api_key_header is None

    def test_init_with_api_key_header(self):
        """Test initialization with API key as header."""
        client = IdentifiedHttpClient(
            base_url="https://api.example.com",
            api_key="test_key",
            api_key_header="X-API-Key",
        )
        assert client.api_key == "test_key"
        assert client.api_key_header == "X-API-Key"

    def test_custom_user_agent(self):
        """Test custom user agent."""
        client = IdentifiedHttpClient(
            base_url="https://api.example.com",
            user_agent="MyApp/1.0",
        )
        assert client.user_agent == "MyApp/1.0"

    def test_default_user_agent(self):
        """Test default user agent is set."""
        client = IdentifiedHttpClient(base_url="https://api.example.com")
        assert "SILO-Framework" in client.user_agent

    def test_build_headers_with_api_key_header(self):
        """Test headers include API key when configured."""
        client = IdentifiedHttpClient(
            base_url="https://api.example.com",
            api_key="test_key",
            api_key_header="Authorization",
        )
        headers = client._build_headers()
        assert headers["Authorization"] == "test_key"
        assert "User-Agent" in headers
        assert "Accept" in headers

    def test_build_headers_without_api_key_header(self):
        """Test headers don't include API key when using param."""
        client = IdentifiedHttpClient(
            base_url="https://api.example.com",
            api_key="test_key",
            api_key_param="api_key",
        )
        headers = client._build_headers()
        assert "api_key" not in headers
        assert "User-Agent" in headers

    def test_add_api_key_to_params(self):
        """Test API key is added to query parameters."""
        client = IdentifiedHttpClient(
            base_url="https://api.example.com",
            api_key="test_key",
            api_key_param="apikey",
        )
        params = client._add_api_key({"foo": "bar"})
        assert params["apikey"] == "test_key"
        assert params["foo"] == "bar"

    def test_add_api_key_to_none_params(self):
        """Test API key is added when params is None."""
        client = IdentifiedHttpClient(
            base_url="https://api.example.com",
            api_key="test_key",
            api_key_param="key",
        )
        params = client._add_api_key(None)
        assert params["key"] == "test_key"

    def test_no_api_key_added_when_using_header(self):
        """Test API key not added to params when using header."""
        client = IdentifiedHttpClient(
            base_url="https://api.example.com",
            api_key="test_key",
            api_key_header="X-API-Key",
        )
        params = client._add_api_key({"foo": "bar"})
        assert "api_key" not in params
        assert params == {"foo": "bar"}

    def test_extra_headers(self):
        """Test extra headers are included."""
        client = IdentifiedHttpClient(
            base_url="https://api.example.com",
            headers={"X-Custom": "value"},
        )
        headers = client._build_headers()
        assert headers["X-Custom"] == "value"

    @pytest.mark.asyncio
    async def test_get_creates_client_lazily(self):
        """Test that HTTP client is created on first request."""
        client = IdentifiedHttpClient(base_url="https://api.example.com")
        assert client._client is None

        # Mock the underlying client creation
        with patch.object(httpx, "AsyncClient") as mock_async_client:
            mock_instance = AsyncMock()
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_instance.get.return_value = mock_response
            mock_async_client.return_value = mock_instance

            await client.get("/test")

            assert client._client is not None
            mock_async_client.assert_called_once()

        await client.close()

    @pytest.mark.asyncio
    async def test_close_clears_client(self):
        """Test that close() clears the client."""
        client = IdentifiedHttpClient(base_url="https://api.example.com")

        # Create a mock client
        mock_http_client = AsyncMock()
        client._client = mock_http_client

        await client.close()

        assert client._client is None
        mock_http_client.aclose.assert_called_once()


class TestMockHttpClient:
    """Test using mock HTTP clients for testing."""

    @pytest.fixture
    def mock_http_client(self):
        """Create a mock HTTP client for testing."""
        mock = AsyncMock()
        mock.close = AsyncMock()
        return mock

    @pytest.fixture
    def mock_response(self):
        """Create a mock HTTP response."""
        response = MagicMock(spec=httpx.Response)
        response.status_code = 200
        response.json.return_value = {"data": "test"}
        response.raise_for_status = MagicMock()
        return response

    @pytest.mark.asyncio
    async def test_mock_client_returns_response(self, mock_http_client, mock_response):
        """Test that mock client returns configured response."""
        mock_http_client.get.return_value = mock_response

        response = await mock_http_client.get("/test", params={"key": "value"})

        assert response.status_code == 200
        assert response.json() == {"data": "test"}
        mock_http_client.get.assert_called_once_with("/test", params={"key": "value"})

    @pytest.mark.asyncio
    async def test_mock_client_can_raise_errors(self, mock_http_client):
        """Test that mock client can simulate errors."""
        mock_http_client.get.side_effect = httpx.TimeoutException("Connection timeout")

        with pytest.raises(httpx.TimeoutException):
            await mock_http_client.get("/test")

    @pytest.mark.asyncio
    async def test_mock_client_rate_limit_response(self, mock_http_client):
        """Test mock client can simulate rate limit response."""
        rate_limit_response = MagicMock(spec=httpx.Response)
        rate_limit_response.status_code = 429
        rate_limit_response.json.return_value = {"error": "rate limited"}

        mock_http_client.get.return_value = rate_limit_response

        response = await mock_http_client.get("/test")
        assert response.status_code == 429


class TestOpenSecretsFetcherWithMock:
    """Test OpenSecretsFetcher with mocked HTTP client."""

    @pytest.fixture
    def mock_http_client(self):
        mock = AsyncMock()
        mock.close = AsyncMock()
        return mock

    @pytest.mark.asyncio
    async def test_fetch_lobbying_data(self, mock_http_client):
        """Test fetching lobbying data with mock."""
        from silo.data_sources.opensecrets import OpenSecretsFetcher

        # Configure mock response
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "response": {
                "industries": [{"total": "5000000"}]
            }
        }
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        # Create fetcher with mock
        fetcher = OpenSecretsFetcher(http_client=mock_http_client)

        # Test
        expenditure = await fetcher.get_lobbying_expenditure("energy")

        assert expenditure == 5_000_000
        mock_http_client.get.assert_called()

        await fetcher.close()


class TestCensusFetcherWithMock:
    """Test CensusFetcher with mocked HTTP client."""

    @pytest.fixture
    def mock_http_client(self):
        mock = AsyncMock()
        mock.close = AsyncMock()
        return mock

    @pytest.mark.asyncio
    async def test_fetch_population(self, mock_http_client):
        """Test fetching population data with mock."""
        from silo.data_sources.census import CensusFetcher

        # Configure mock response (Census returns list of lists)
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = [
            ["POP", "us"],
            ["331000000", "1"]
        ]
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        # Create fetcher with mock
        fetcher = CensusFetcher(http_client=mock_http_client)

        # Test
        population = await fetcher.get_population()

        assert population == 331_000_000
        mock_http_client.get.assert_called()

        await fetcher.close()
