"""Tests for GovInfo API (GPO) fetcher."""

import pytest
from unittest.mock import AsyncMock, MagicMock
from datetime import date

from silo.data_sources.govinfo import GovInfoFetcher


class TestGovInfoFetcher:
    """Test GovInfo API fetcher with mocked HTTP client."""

    @pytest.fixture
    def mock_http_client(self):
        """Create a mock HTTP client."""
        mock = AsyncMock()
        mock.close = AsyncMock()
        return mock

    def test_init_with_injected_client(self, mock_http_client):
        """Test initialization with injected HTTP client."""
        fetcher = GovInfoFetcher(http_client=mock_http_client)
        assert fetcher._client is mock_http_client

    def test_factory_creates_default_client(self):
        """Test factory method creates properly configured fetcher."""
        fetcher = GovInfoFetcher.create(api_key="test_key")
        assert fetcher._client is not None

    @pytest.mark.asyncio
    async def test_search_collections(self, mock_http_client):
        """Test searching within a collection."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "count": 100,
            "nextPage": None,
            "packages": [
                {
                    "packageId": "BILLS-118hr1ih",
                    "title": "Test Bill Title",
                    "dateIssued": "2023-01-09",
                    "docClass": "hr",
                    "congress": "118",
                },
                {
                    "packageId": "BILLS-118hr2ih",
                    "title": "Another Bill",
                    "dateIssued": "2023-01-10",
                    "docClass": "hr",
                    "congress": "118",
                },
            ],
        }
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = GovInfoFetcher(http_client=mock_http_client)
        results = await fetcher.search_collection("BILLS", query="environment")

        assert len(results) == 2
        assert results[0]["packageId"] == "BILLS-118hr1ih"
        mock_http_client.get.assert_called_once()

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_get_package(self, mock_http_client):
        """Test fetching a package by ID."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "packageId": "BILLS-118hr1ih",
            "title": "For the People Act of 2023",
            "dateIssued": "2023-01-09",
            "docClass": "hr",
            "congress": "118",
            "billNumber": "1",
            "billType": "hr",
            "billVersion": "ih",
            "isAppropriation": False,
            "isPrivate": False,
            "download": {
                "pdfLink": "https://api.govinfo.gov/packages/BILLS-118hr1ih/pdf",
                "txtLink": "https://api.govinfo.gov/packages/BILLS-118hr1ih/text",
                "xmlLink": "https://api.govinfo.gov/packages/BILLS-118hr1ih/xml",
            },
        }
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = GovInfoFetcher(http_client=mock_http_client)
        package = await fetcher.get_package("BILLS-118hr1ih")

        assert package["packageId"] == "BILLS-118hr1ih"
        assert package["billNumber"] == "1"
        mock_http_client.get.assert_called_once()

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_get_bill_text(self, mock_http_client):
        """Test fetching bill text."""
        # First call gets package info
        package_response = MagicMock()
        package_response.status_code = 200
        package_response.json.return_value = {
            "packageId": "BILLS-118hr1ih",
            "download": {
                "txtLink": "https://api.govinfo.gov/packages/BILLS-118hr1ih/text",
            },
        }
        package_response.raise_for_status = MagicMock()

        # Second call gets text content
        text_response = MagicMock()
        text_response.status_code = 200
        text_response.text = "Be it enacted by the Senate and House..."
        text_response.raise_for_status = MagicMock()

        mock_http_client.get.side_effect = [package_response, text_response]

        fetcher = GovInfoFetcher(http_client=mock_http_client)
        text = await fetcher.get_bill_text("BILLS-118hr1ih")

        assert "enacted" in text
        assert mock_http_client.get.call_count == 2

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_get_collections(self, mock_http_client):
        """Test listing available collections."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "collections": [
                {"collectionCode": "BILLS", "collectionName": "Congressional Bills"},
                {"collectionCode": "PLAW", "collectionName": "Public and Private Laws"},
                {"collectionCode": "CFR", "collectionName": "Code of Federal Regulations"},
                {"collectionCode": "FR", "collectionName": "Federal Register"},
            ],
        }
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = GovInfoFetcher(http_client=mock_http_client)
        collections = await fetcher.get_collections()

        assert len(collections) == 4
        assert collections[0]["collectionCode"] == "BILLS"

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_search_bills_by_congress(self, mock_http_client):
        """Test searching bills by congress number."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "count": 5000,
            "packages": [
                {"packageId": "BILLS-118hr1ih", "congress": "118"},
            ],
        }
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = GovInfoFetcher(http_client=mock_http_client)
        bills = await fetcher.search_bills_by_congress(118)

        assert len(bills) == 1
        mock_http_client.get.assert_called_once()

        # Verify congress filter was passed
        call_args = mock_http_client.get.call_args
        params = call_args.kwargs.get("params") or call_args[1].get("params")
        assert params["congress"] == "118"

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_get_public_laws(self, mock_http_client):
        """Test fetching public laws by congress."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "count": 200,
            "packages": [
                {
                    "packageId": "PLAW-118publ1",
                    "title": "Public Law 118-1",
                    "dateIssued": "2023-04-10",
                },
            ],
        }
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = GovInfoFetcher(http_client=mock_http_client)
        laws = await fetcher.get_public_laws(118)

        assert len(laws) == 1
        assert laws[0]["packageId"] == "PLAW-118publ1"

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_search_by_date_range(self, mock_http_client):
        """Test searching with date range."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"count": 50, "packages": []}
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = GovInfoFetcher(http_client=mock_http_client)
        await fetcher.search_collection(
            "BILLS",
            start_date=date(2023, 1, 1),
            end_date=date(2023, 6, 30),
        )

        call_args = mock_http_client.get.call_args
        params = call_args.kwargs.get("params") or call_args[1].get("params")
        assert params["publishDateStart"] == "2023-01-01"
        assert params["publishDateEnd"] == "2023-06-30"

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_health_check_success(self, mock_http_client):
        """Test health check returns True when API is available."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_http_client.get.return_value = mock_response

        fetcher = GovInfoFetcher(http_client=mock_http_client)
        is_healthy = await fetcher.health_check()

        assert is_healthy is True

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_health_check_failure(self, mock_http_client):
        """Test health check returns False when API fails."""
        mock_http_client.get.side_effect = Exception("Connection error")

        fetcher = GovInfoFetcher(http_client=mock_http_client)
        is_healthy = await fetcher.health_check()

        assert is_healthy is False

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_close_delegates_to_client(self, mock_http_client):
        """Test close() delegates to HTTP client."""
        fetcher = GovInfoFetcher(http_client=mock_http_client)
        await fetcher.close()

        mock_http_client.close.assert_called_once()
