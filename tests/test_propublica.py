"""Tests for ProPublica Nonprofit Explorer fetcher."""

import pytest
from unittest.mock import AsyncMock, MagicMock

from silo.data_sources.propublica import ProPublicaFetcher


class TestProPublicaFetcher:
    """Test ProPublica Nonprofit Explorer fetcher with mocked HTTP client."""

    @pytest.fixture
    def mock_http_client(self):
        """Create a mock HTTP client."""
        mock = AsyncMock()
        mock.close = AsyncMock()
        return mock

    def test_init_with_injected_client(self, mock_http_client):
        """Test initialization with injected HTTP client."""
        fetcher = ProPublicaFetcher(http_client=mock_http_client)
        assert fetcher._client is mock_http_client

    def test_factory_creates_default_client(self):
        """Test factory method creates properly configured fetcher."""
        fetcher = ProPublicaFetcher.create()
        # ProPublica doesn't require API key
        assert fetcher._client is not None

    @pytest.mark.asyncio
    async def test_search_nonprofits(self, mock_http_client):
        """Test searching for nonprofits by name."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "total_results": 2,
            "organizations": [
                {
                    "ein": "123456789",
                    "name": "Test Nonprofit One",
                    "city": "Washington",
                    "state": "DC",
                    "ntee_code": "Q33",
                },
                {
                    "ein": "987654321",
                    "name": "Test Nonprofit Two",
                    "city": "New York",
                    "state": "NY",
                    "ntee_code": "Q33",
                },
            ],
        }
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = ProPublicaFetcher(http_client=mock_http_client)
        results = await fetcher.search_nonprofits("Test Nonprofit")

        assert len(results) == 2
        assert results[0]["ein"] == "123456789"
        mock_http_client.get.assert_called_once()

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_get_organization_by_ein(self, mock_http_client):
        """Test fetching organization details by EIN."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "organization": {
                "ein": "123456789",
                "name": "Test Organization",
                "city": "Washington",
                "state": "DC",
                "ntee_code": "Q33",
                "subsection_code": 3,
                "classification_codes": "1000",
                "ruling_date": "1990-01",
                "asset_amount": 50000000,
                "income_amount": 10000000,
            },
            "filings_with_data": [
                {
                    "tax_prd_yr": 2022,
                    "totrevenue": 10000000,
                    "totfuncexpns": 9500000,
                    "totassetsend": 50000000,
                    "totliabend": 5000000,
                },
            ],
        }
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = ProPublicaFetcher(http_client=mock_http_client)
        org = await fetcher.get_organization("123456789")

        assert org["organization"]["ein"] == "123456789"
        assert org["organization"]["asset_amount"] == 50000000
        mock_http_client.get.assert_called_once()

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_get_organization_assets(self, mock_http_client):
        """Test fetching organization total assets."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "organization": {
                "ein": "123456789",
                "name": "Test Organization",
                "asset_amount": 75000000,
            },
            "filings_with_data": [],
        }
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = ProPublicaFetcher(http_client=mock_http_client)
        assets = await fetcher.get_organization_assets("123456789")

        assert assets == 75000000

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_get_organization_assets_from_filings(self, mock_http_client):
        """Test fetching assets from most recent filing."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "organization": {
                "ein": "123456789",
                "name": "Test Organization",
                "asset_amount": 0,  # No org-level amount
            },
            "filings_with_data": [
                {"tax_prd_yr": 2022, "totassetsend": 100000000},
                {"tax_prd_yr": 2021, "totassetsend": 90000000},
            ],
        }
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = ProPublicaFetcher(http_client=mock_http_client)
        assets = await fetcher.get_organization_assets("123456789")

        # Should return most recent filing's assets
        assert assets == 100000000

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_get_industry_nonprofits_count(self, mock_http_client):
        """Test counting nonprofits by NTEE code (industry)."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "total_results": 1500,
            "organizations": [],  # We only need the count
        }
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = ProPublicaFetcher(http_client=mock_http_client)
        count = await fetcher.get_industry_nonprofit_count("Q33")

        assert count == 1500

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_get_aggregated_industry_assets(self, mock_http_client):
        """Test aggregating assets for nonprofits in an industry."""
        # First call returns search results
        search_response = MagicMock()
        search_response.status_code = 200
        search_response.json.return_value = {
            "total_results": 2,
            "organizations": [
                {"ein": "111111111", "name": "Org 1"},
                {"ein": "222222222", "name": "Org 2"},
            ],
        }
        search_response.raise_for_status = MagicMock()

        # Subsequent calls return org details
        org1_response = MagicMock()
        org1_response.status_code = 200
        org1_response.json.return_value = {
            "organization": {"ein": "111111111", "asset_amount": 10000000},
            "filings_with_data": [],
        }
        org1_response.raise_for_status = MagicMock()

        org2_response = MagicMock()
        org2_response.status_code = 200
        org2_response.json.return_value = {
            "organization": {"ein": "222222222", "asset_amount": 20000000},
            "filings_with_data": [],
        }
        org2_response.raise_for_status = MagicMock()

        mock_http_client.get.side_effect = [
            search_response,
            org1_response,
            org2_response,
        ]

        fetcher = ProPublicaFetcher(http_client=mock_http_client)
        total_assets = await fetcher.get_industry_aggregated_assets("Q33", limit=2)

        assert total_assets == 30000000
        assert mock_http_client.get.call_count == 3

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_health_check_success(self, mock_http_client):
        """Test health check returns True when API is available."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_http_client.get.return_value = mock_response

        fetcher = ProPublicaFetcher(http_client=mock_http_client)
        is_healthy = await fetcher.health_check()

        assert is_healthy is True

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_health_check_failure(self, mock_http_client):
        """Test health check returns False when API fails."""
        mock_http_client.get.side_effect = Exception("Connection error")

        fetcher = ProPublicaFetcher(http_client=mock_http_client)
        is_healthy = await fetcher.health_check()

        assert is_healthy is False

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_close_delegates_to_client(self, mock_http_client):
        """Test close() delegates to HTTP client."""
        fetcher = ProPublicaFetcher(http_client=mock_http_client)
        await fetcher.close()

        mock_http_client.close.assert_called_once()
