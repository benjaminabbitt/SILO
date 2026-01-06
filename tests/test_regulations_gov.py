"""Tests for Regulations.gov API fetcher."""

import pytest
from unittest.mock import AsyncMock, MagicMock
from datetime import date

from silo.data_sources.regulations_gov import RegulationsGovFetcher


class TestRegulationsGovFetcher:
    """Test Regulations.gov API fetcher with mocked HTTP client."""

    @pytest.fixture
    def mock_http_client(self):
        """Create a mock HTTP client."""
        mock = AsyncMock()
        mock.close = AsyncMock()
        return mock

    def test_init_with_injected_client(self, mock_http_client):
        """Test initialization with injected HTTP client."""
        fetcher = RegulationsGovFetcher(http_client=mock_http_client)
        assert fetcher._client is mock_http_client

    def test_factory_creates_default_client(self):
        """Test factory method creates properly configured fetcher."""
        fetcher = RegulationsGovFetcher.create(api_key="test_key")
        assert fetcher._client is not None

    @pytest.mark.asyncio
    async def test_search_documents(self, mock_http_client):
        """Test searching for documents."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "data": [
                {
                    "id": "EPA-HQ-OAR-2023-0001-0001",
                    "type": "documents",
                    "attributes": {
                        "documentId": "EPA-HQ-OAR-2023-0001-0001",
                        "title": "Proposed Rule for Air Quality",
                        "documentType": "Proposed Rule",
                        "agencyId": "EPA",
                        "postedDate": "2023-06-15",
                        "commentStartDate": "2023-06-15",
                        "commentEndDate": "2023-08-15",
                    },
                },
                {
                    "id": "EPA-HQ-OAR-2023-0001-0002",
                    "type": "documents",
                    "attributes": {
                        "documentId": "EPA-HQ-OAR-2023-0001-0002",
                        "title": "Supporting Document",
                        "documentType": "Supporting & Related Material",
                    },
                },
            ],
            "meta": {"totalElements": 100},
        }
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = RegulationsGovFetcher(http_client=mock_http_client)
        results = await fetcher.search_documents("air quality")

        assert len(results) == 2
        assert results[0]["id"] == "EPA-HQ-OAR-2023-0001-0001"
        mock_http_client.get.assert_called_once()

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_get_document_by_id(self, mock_http_client):
        """Test fetching document by ID."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "data": {
                "id": "EPA-HQ-OAR-2023-0001-0001",
                "type": "documents",
                "attributes": {
                    "documentId": "EPA-HQ-OAR-2023-0001-0001",
                    "title": "Proposed Rule for Air Quality",
                    "documentType": "Proposed Rule",
                    "agencyId": "EPA",
                    "docketId": "EPA-HQ-OAR-2023-0001",
                    "abstract": "This proposed rule establishes...",
                    "rin": "2060-AV60",
                },
            },
        }
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = RegulationsGovFetcher(http_client=mock_http_client)
        doc = await fetcher.get_document("EPA-HQ-OAR-2023-0001-0001")

        assert doc["id"] == "EPA-HQ-OAR-2023-0001-0001"
        assert doc["attributes"]["rin"] == "2060-AV60"
        mock_http_client.get.assert_called_once()

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_get_docket(self, mock_http_client):
        """Test fetching docket by ID."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "data": {
                "id": "EPA-HQ-OAR-2023-0001",
                "type": "dockets",
                "attributes": {
                    "docketId": "EPA-HQ-OAR-2023-0001",
                    "title": "Air Quality Standards Revision",
                    "agencyId": "EPA",
                    "docketType": "Rulemaking",
                },
            },
        }
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = RegulationsGovFetcher(http_client=mock_http_client)
        docket = await fetcher.get_docket("EPA-HQ-OAR-2023-0001")

        assert docket["id"] == "EPA-HQ-OAR-2023-0001"
        mock_http_client.get.assert_called_once()

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_get_comments_for_document(self, mock_http_client):
        """Test fetching comments for a document."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "data": [
                {
                    "id": "EPA-HQ-OAR-2023-0001-0100",
                    "type": "comments",
                    "attributes": {
                        "commentId": "EPA-HQ-OAR-2023-0001-0100",
                        "title": "Public Comment",
                        "postedDate": "2023-07-01",
                    },
                },
            ],
            "meta": {"totalElements": 500},
        }
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = RegulationsGovFetcher(http_client=mock_http_client)
        comments = await fetcher.get_comments("EPA-HQ-OAR-2023-0001-0001")

        assert len(comments) == 1
        mock_http_client.get.assert_called_once()

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_count_comments(self, mock_http_client):
        """Test counting comments for a document."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "data": [],
            "meta": {"totalElements": 1500},
        }
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = RegulationsGovFetcher(http_client=mock_http_client)
        count = await fetcher.count_comments("EPA-HQ-OAR-2023-0001-0001")

        assert count == 1500

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_search_by_agency(self, mock_http_client):
        """Test searching documents by agency."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "data": [{"id": "EPA-doc-1", "type": "documents"}],
            "meta": {"totalElements": 50},
        }
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = RegulationsGovFetcher(http_client=mock_http_client)
        await fetcher.search_documents(agency_id="EPA")

        call_args = mock_http_client.get.call_args
        params = call_args.kwargs.get("params") or call_args[1].get("params")
        assert params["filter[agencyId]"] == "EPA"

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_search_by_document_type(self, mock_http_client):
        """Test searching documents by type."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"data": [], "meta": {"totalElements": 0}}
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = RegulationsGovFetcher(http_client=mock_http_client)
        await fetcher.search_documents(document_type="Proposed Rule")

        call_args = mock_http_client.get.call_args
        params = call_args.kwargs.get("params") or call_args[1].get("params")
        assert params["filter[documentType]"] == "Proposed Rule"

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_search_by_date_range(self, mock_http_client):
        """Test searching with date range."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"data": [], "meta": {"totalElements": 0}}
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = RegulationsGovFetcher(http_client=mock_http_client)
        await fetcher.search_documents(
            posted_date_start=date(2023, 1, 1),
            posted_date_end=date(2023, 6, 30),
        )

        call_args = mock_http_client.get.call_args
        params = call_args.kwargs.get("params") or call_args[1].get("params")
        assert params["filter[postedDate][ge]"] == "2023-01-01"
        assert params["filter[postedDate][le]"] == "2023-06-30"

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_get_agencies(self, mock_http_client):
        """Test fetching list of agencies."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "data": [
                {"id": "EPA", "attributes": {"name": "Environmental Protection Agency"}},
                {"id": "DOE", "attributes": {"name": "Department of Energy"}},
            ],
        }
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = RegulationsGovFetcher(http_client=mock_http_client)
        agencies = await fetcher.get_agencies()

        assert len(agencies) == 2
        assert agencies[0]["id"] == "EPA"

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_get_open_comment_periods(self, mock_http_client):
        """Test fetching documents with open comment periods."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "data": [
                {
                    "id": "EPA-doc-1",
                    "attributes": {
                        "commentEndDate": "2023-12-31",
                        "openForComment": True,
                    },
                },
            ],
            "meta": {"totalElements": 100},
        }
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = RegulationsGovFetcher(http_client=mock_http_client)
        open_docs = await fetcher.get_open_comment_periods()

        assert len(open_docs) == 1
        mock_http_client.get.assert_called_once()

        # Verify openForComment filter
        call_args = mock_http_client.get.call_args
        params = call_args.kwargs.get("params") or call_args[1].get("params")
        assert params["filter[commentEndDate][ge]"] is not None

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_health_check_success(self, mock_http_client):
        """Test health check returns True when API is available."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_http_client.get.return_value = mock_response

        fetcher = RegulationsGovFetcher(http_client=mock_http_client)
        is_healthy = await fetcher.health_check()

        assert is_healthy is True

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_health_check_failure(self, mock_http_client):
        """Test health check returns False when API fails."""
        mock_http_client.get.side_effect = Exception("Connection error")

        fetcher = RegulationsGovFetcher(http_client=mock_http_client)
        is_healthy = await fetcher.health_check()

        assert is_healthy is False

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_close_delegates_to_client(self, mock_http_client):
        """Test close() delegates to HTTP client."""
        fetcher = RegulationsGovFetcher(http_client=mock_http_client)
        await fetcher.close()

        mock_http_client.close.assert_called_once()
