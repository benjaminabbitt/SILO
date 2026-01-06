"""Tests for Federal Register API fetcher."""

import pytest
from unittest.mock import AsyncMock, MagicMock
from datetime import date

from silo.data_sources.federal_register import FederalRegisterFetcher


class TestFederalRegisterFetcher:
    """Test Federal Register API fetcher with mocked HTTP client."""

    @pytest.fixture
    def mock_http_client(self):
        """Create a mock HTTP client."""
        mock = AsyncMock()
        mock.close = AsyncMock()
        return mock

    def test_init_with_injected_client(self, mock_http_client):
        """Test initialization with injected HTTP client."""
        fetcher = FederalRegisterFetcher(http_client=mock_http_client)
        assert fetcher._client is mock_http_client

    def test_factory_creates_default_client(self):
        """Test factory method creates properly configured fetcher."""
        fetcher = FederalRegisterFetcher.create()
        # Federal Register doesn't require API key
        assert fetcher._client is not None

    @pytest.mark.asyncio
    async def test_search_documents(self, mock_http_client):
        """Test searching for documents."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "count": 2,
            "results": [
                {
                    "document_number": "2023-12345",
                    "title": "Test Rule One",
                    "type": "Rule",
                    "publication_date": "2023-06-15",
                    "agencies": [{"name": "Environmental Protection Agency"}],
                },
                {
                    "document_number": "2023-12346",
                    "title": "Test Rule Two",
                    "type": "Proposed Rule",
                    "publication_date": "2023-06-14",
                    "agencies": [{"name": "Department of Energy"}],
                },
            ],
        }
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = FederalRegisterFetcher(http_client=mock_http_client)
        results = await fetcher.search_documents("environmental regulation")

        assert len(results) == 2
        assert results[0]["document_number"] == "2023-12345"
        mock_http_client.get.assert_called_once()

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_get_document_by_number(self, mock_http_client):
        """Test fetching document by document number."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "document_number": "2023-12345",
            "title": "Test Rule",
            "type": "Rule",
            "abstract": "This rule establishes new requirements...",
            "publication_date": "2023-06-15",
            "effective_on": "2023-07-15",
            "agencies": [{"name": "EPA", "id": 145}],
            "cfr_references": [{"title": 40, "part": 60}],
            "regulation_id_numbers": ["EPA-HQ-OAR-2023-0001"],
            "docket_ids": ["EPA-HQ-OAR-2023-0001"],
        }
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = FederalRegisterFetcher(http_client=mock_http_client)
        doc = await fetcher.get_document("2023-12345")

        assert doc["document_number"] == "2023-12345"
        assert doc["type"] == "Rule"
        mock_http_client.get.assert_called_once()

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_get_rules_by_agency(self, mock_http_client):
        """Test fetching rules by agency."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "count": 150,
            "results": [
                {
                    "document_number": "2023-00001",
                    "title": "EPA Rule",
                    "type": "Rule",
                },
            ],
        }
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = FederalRegisterFetcher(http_client=mock_http_client)
        rules = await fetcher.get_rules_by_agency("environmental-protection-agency")

        assert len(rules) == 1
        mock_http_client.get.assert_called_once()

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_get_rules_by_date_range(self, mock_http_client):
        """Test fetching rules within a date range."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "count": 50,
            "results": [
                {"document_number": "2023-00001", "type": "Rule"},
                {"document_number": "2023-00002", "type": "Rule"},
            ],
        }
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = FederalRegisterFetcher(http_client=mock_http_client)
        rules = await fetcher.get_rules_by_date_range(
            start_date=date(2023, 1, 1),
            end_date=date(2023, 6, 30),
        )

        assert len(rules) == 2
        mock_http_client.get.assert_called_once()

        # Verify date params were passed
        call_args = mock_http_client.get.call_args
        params = call_args.kwargs.get("params") or call_args[1].get("params")
        assert params["conditions[publication_date][gte]"] == "2023-01-01"
        assert params["conditions[publication_date][lte]"] == "2023-06-30"

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_get_proposed_rules(self, mock_http_client):
        """Test fetching proposed rules."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "count": 25,
            "results": [
                {"document_number": "2023-00001", "type": "Proposed Rule"},
            ],
        }
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = FederalRegisterFetcher(http_client=mock_http_client)
        rules = await fetcher.get_proposed_rules()

        assert len(rules) == 1
        mock_http_client.get.assert_called_once()

        # Verify type filter was applied
        call_args = mock_http_client.get.call_args
        params = call_args.kwargs.get("params") or call_args[1].get("params")
        assert params["conditions[type][]"] == "PRORULE"

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_get_final_rules(self, mock_http_client):
        """Test fetching final rules."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "count": 100,
            "results": [
                {"document_number": "2023-00001", "type": "Rule"},
            ],
        }
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = FederalRegisterFetcher(http_client=mock_http_client)
        rules = await fetcher.get_final_rules()

        assert len(rules) == 1
        mock_http_client.get.assert_called_once()

        # Verify type filter was applied
        call_args = mock_http_client.get.call_args
        params = call_args.kwargs.get("params") or call_args[1].get("params")
        assert params["conditions[type][]"] == "RULE"

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_count_rules_by_agency(self, mock_http_client):
        """Test counting rules by agency."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "count": 500,
            "results": [],
        }
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = FederalRegisterFetcher(http_client=mock_http_client)
        count = await fetcher.count_rules_by_agency("environmental-protection-agency")

        assert count == 500

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_get_agencies(self, mock_http_client):
        """Test fetching list of agencies."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = [
            {"id": 145, "name": "Environmental Protection Agency", "slug": "environmental-protection-agency"},
            {"id": 466, "name": "Department of Energy", "slug": "energy-department"},
        ]
        mock_response.raise_for_status = MagicMock()
        mock_http_client.get.return_value = mock_response

        fetcher = FederalRegisterFetcher(http_client=mock_http_client)
        agencies = await fetcher.get_agencies()

        assert len(agencies) == 2
        assert agencies[0]["slug"] == "environmental-protection-agency"

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_health_check_success(self, mock_http_client):
        """Test health check returns True when API is available."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_http_client.get.return_value = mock_response

        fetcher = FederalRegisterFetcher(http_client=mock_http_client)
        is_healthy = await fetcher.health_check()

        assert is_healthy is True

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_health_check_failure(self, mock_http_client):
        """Test health check returns False when API fails."""
        mock_http_client.get.side_effect = Exception("Connection error")

        fetcher = FederalRegisterFetcher(http_client=mock_http_client)
        is_healthy = await fetcher.health_check()

        assert is_healthy is False

        await fetcher.close()

    @pytest.mark.asyncio
    async def test_close_delegates_to_client(self, mock_http_client):
        """Test close() delegates to HTTP client."""
        fetcher = FederalRegisterFetcher(http_client=mock_http_client)
        await fetcher.close()

        mock_http_client.close.assert_called_once()
