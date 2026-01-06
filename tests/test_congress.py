"""Tests for congressional bill fetcher module."""

import pytest
from datetime import date
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
import asyncio

from silo.congress.models import (
    Bill,
    BillStatus,
    BillType,
    Chamber,
    BillAction,
    BillSponsor,
    get_congress_for_year,
    get_congresses_for_range,
    CONGRESS_YEARS,
)
from silo.congress.fetcher import (
    CongressBillFetcher,
    CongressApiClient,
    YamlBillSaver,
    ExponentialBackoff,
    RateLimitConfig,
)


class TestRateLimitConfig:
    """Test rate limit configuration constants."""

    def test_requests_per_hour(self):
        """Test rate limit matches Congress.gov API (5000/hour)."""
        assert RateLimitConfig.REQUESTS_PER_HOUR == 5000

    def test_default_delay_respects_rate_limit(self):
        """Test default delay keeps us under the rate limit."""
        # With 0.75s delay, we make at most 4800 requests/hour
        max_requests_per_hour = 3600 / RateLimitConfig.DEFAULT_DELAY
        assert max_requests_per_hour <= RateLimitConfig.REQUESTS_PER_HOUR

    def test_backoff_configuration(self):
        """Test exponential backoff configuration."""
        assert RateLimitConfig.INITIAL_BACKOFF == 1.0
        assert RateLimitConfig.MAX_BACKOFF == 300.0  # 5 minutes
        assert RateLimitConfig.BACKOFF_MULTIPLIER == 2.0
        assert RateLimitConfig.MAX_RETRIES == 5


class TestExponentialBackoff:
    """Test exponential backoff implementation."""

    def test_initial_delay(self):
        """Test first delay is close to initial value."""
        backoff = ExponentialBackoff(initial=1.0, jitter=0)
        delay = backoff.get_delay()
        assert delay == 1.0

    def test_exponential_growth(self):
        """Test delay grows exponentially."""
        backoff = ExponentialBackoff(initial=1.0, multiplier=2.0, jitter=0)
        delays = [backoff.get_delay() for _ in range(4)]
        assert delays == [1.0, 2.0, 4.0, 8.0]

    def test_max_backoff(self):
        """Test delay doesn't exceed maximum."""
        backoff = ExponentialBackoff(initial=1.0, multiplier=2.0, maximum=5.0, jitter=0)
        # After several attempts, should hit max
        for _ in range(10):
            delay = backoff.get_delay()
        assert delay == 5.0

    def test_reset(self):
        """Test reset returns to initial delay."""
        backoff = ExponentialBackoff(initial=1.0, multiplier=2.0, jitter=0)
        backoff.get_delay()
        backoff.get_delay()
        backoff.reset()
        assert backoff.get_delay() == 1.0

    def test_jitter_adds_randomness(self):
        """Test jitter adds variation to delays."""
        backoff = ExponentialBackoff(initial=10.0, jitter=0.1)
        delays = [backoff.get_delay() for _ in range(100)]
        # Reset and get again - should not all be exactly the same
        backoff.reset()
        # With 10% jitter on 10.0, delays should be between 9.0 and 11.0
        # Not all should be exactly 10.0
        assert not all(d == 10.0 for d in delays)

    def test_attempt_counter(self):
        """Test attempt counter increments correctly."""
        backoff = ExponentialBackoff()
        assert backoff.attempt == 0
        backoff.get_delay()
        assert backoff.attempt == 1
        backoff.get_delay()
        assert backoff.attempt == 2
        backoff.reset()
        assert backoff.attempt == 0


class TestCongressYears:
    """Test congress-to-year mapping."""

    def test_get_congress_for_2015(self):
        """Test 2015 maps to 114th Congress."""
        assert get_congress_for_year(2015) == 114

    def test_get_congress_for_2024(self):
        """Test 2024 maps to 118th Congress."""
        assert get_congress_for_year(2024) == 118

    def test_get_congress_for_2025(self):
        """Test 2025 maps to 119th Congress."""
        assert get_congress_for_year(2025) == 119

    def test_get_congresses_for_range(self):
        """Test getting all congresses for 2015-2025."""
        congresses = get_congresses_for_range(2015, 2025)
        assert congresses == [114, 115, 116, 117, 118, 119]

    def test_invalid_year_raises_error(self):
        """Test invalid year raises ValueError."""
        with pytest.raises(ValueError):
            get_congress_for_year(2000)


class TestBillModel:
    """Test Bill model."""

    @pytest.fixture
    def sample_bill(self):
        """Create a sample bill."""
        return Bill(
            congress=118,
            bill_type=BillType.HR,
            bill_number=1,
            bill_id="hr1-118",
            title="For the People Act",
            short_title="For the People Act of 2023",
            origin_chamber=Chamber.HOUSE,
            introduced_date=date(2023, 1, 9),
            status=BillStatus.REFERRED_TO_COMMITTEE,
            latest_action="Referred to committees",
            congress_gov_url="https://www.congress.gov/bill/118th-congress/house-bill/1",
            cosponsors_count=220,
            sponsor=BillSponsor(
                name="Rep. Sarbanes, John P. [D-MD-3]",
                party="D",
                state="MD",
                district="3",
            ),
        )

    def test_bill_display_number(self, sample_bill):
        """Test display number formatting."""
        assert sample_bill.display_number == "H.R. 1"

    def test_bill_chamber_prefix(self, sample_bill):
        """Test chamber prefix."""
        assert sample_bill.chamber_prefix == "H.R."

    def test_senate_bill_prefix(self):
        """Test Senate bill prefix."""
        bill = Bill(
            congress=118,
            bill_type=BillType.S,
            bill_number=1,
            bill_id="s1-118",
            title="Test Senate Bill",
            origin_chamber=Chamber.SENATE,
            introduced_date=date(2023, 1, 3),
            status=BillStatus.INTRODUCED,
            congress_gov_url="https://www.congress.gov/bill/118th-congress/senate-bill/1",
        )
        assert bill.chamber_prefix == "S."
        assert bill.display_number == "S. 1"

    def test_joint_resolution_prefix(self):
        """Test joint resolution prefix."""
        bill = Bill(
            congress=118,
            bill_type=BillType.HJRES,
            bill_number=1,
            bill_id="hjres1-118",
            title="Joint Resolution",
            origin_chamber=Chamber.HOUSE,
            introduced_date=date(2023, 1, 3),
            status=BillStatus.INTRODUCED,
            congress_gov_url="https://www.congress.gov/bill/118th-congress/house-joint-resolution/1",
        )
        assert bill.chamber_prefix == "H.J.Res."

    def test_to_yaml_dict(self, sample_bill):
        """Test YAML serialization."""
        yaml_dict = sample_bill.to_yaml_dict()
        assert yaml_dict["bill_id"] == "hr1-118"
        assert yaml_dict["congress"] == 118
        assert yaml_dict["display_number"] == "H.R. 1"
        assert yaml_dict["status"] == "referred_to_committee"
        assert yaml_dict["links"]["congress_gov"] == sample_bill.congress_gov_url
        assert yaml_dict["sponsor"]["name"] == "Rep. Sarbanes, John P. [D-MD-3]"


class TestBillStatus:
    """Test bill status enumeration."""

    def test_all_statuses_defined(self):
        """Test all expected statuses exist."""
        statuses = [
            BillStatus.INTRODUCED,
            BillStatus.REFERRED_TO_COMMITTEE,
            BillStatus.REPORTED_BY_COMMITTEE,
            BillStatus.PASSED_HOUSE,
            BillStatus.PASSED_SENATE,
            BillStatus.PASSED_BOTH,
            BillStatus.SENT_TO_PRESIDENT,
            BillStatus.BECAME_LAW,
            BillStatus.VETOED,
            BillStatus.VETO_OVERRIDDEN,
            BillStatus.DIED_IN_COMMITTEE,
            BillStatus.DIED_ON_FLOOR,
            BillStatus.FAILED_PASSAGE,
            BillStatus.WITHDRAWN,
        ]
        assert all(s in BillStatus for s in statuses)


class TestYamlBillSaver:
    """Test YAML bill saver."""

    @pytest.fixture
    def sample_bill(self):
        return Bill(
            congress=118,
            bill_type=BillType.HR,
            bill_number=1,
            bill_id="hr1-118",
            title="Test Bill",
            origin_chamber=Chamber.HOUSE,
            introduced_date=date(2023, 1, 9),
            status=BillStatus.INTRODUCED,
            congress_gov_url="https://www.congress.gov/bill/118th-congress/house-bill/1",
        )

    @pytest.mark.asyncio
    async def test_save_creates_file(self, sample_bill, tmp_path):
        """Test saving a bill creates the YAML file."""
        saver = YamlBillSaver(output_dir=tmp_path)
        file_path = await saver.save(sample_bill)

        assert file_path.exists()
        assert file_path.name == "hr1.yaml"
        assert file_path.parent.name == "hr"
        assert file_path.parent.parent.name == "118"

    @pytest.mark.asyncio
    async def test_save_content(self, sample_bill, tmp_path):
        """Test saved content is valid YAML."""
        import yaml

        saver = YamlBillSaver(output_dir=tmp_path)
        file_path = await saver.save(sample_bill)

        with open(file_path) as f:
            data = yaml.safe_load(f)

        assert data["bill_id"] == "hr1-118"
        assert data["title"] == "Test Bill"


class TestCongressApiClient:
    """Test Congress API client."""

    @pytest.mark.asyncio
    async def test_rate_limiting(self):
        """Test that requests are rate-limited."""
        import time

        # Create a mock HTTP client
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"test": "data"}
        mock_response.raise_for_status = MagicMock()

        mock_http_client = AsyncMock()
        mock_http_client.get.return_value = mock_response
        mock_http_client.close = AsyncMock()

        # Create client with short delay for testing, injecting mock
        client = CongressApiClient(http_client=mock_http_client, delay=0.1)

        # Make two requests and measure time
        start = time.monotonic()
        await client.get("/test1")
        await client.get("/test2")
        elapsed = time.monotonic() - start

        # Should take at least the delay time between requests
        assert elapsed >= 0.1

        await client.close()


class TestCongressBillFetcher:
    """Test Congress bill fetcher with mocked dependencies."""

    @pytest.fixture
    def mock_api_client(self):
        """Create a mock API client."""
        client = AsyncMock(spec=CongressApiClient)
        return client

    @pytest.fixture
    def mock_bill_saver(self):
        """Create a mock bill saver."""
        saver = AsyncMock()
        saver.save.return_value = Path("/tmp/test.yaml")
        return saver

    @pytest.fixture
    def fetcher(self, mock_api_client, mock_bill_saver):
        """Create a fetcher with mocked dependencies."""
        return CongressBillFetcher(
            api_client=mock_api_client,
            bill_saver=mock_bill_saver,
        )

    def test_ioc_injection(self, mock_api_client, mock_bill_saver):
        """Test that dependencies are injected via constructor."""
        fetcher = CongressBillFetcher(
            api_client=mock_api_client,
            bill_saver=mock_bill_saver,
        )
        assert fetcher.api_client is mock_api_client
        assert fetcher.bill_saver is mock_bill_saver

    def test_factory_method(self):
        """Test factory method creates properly configured fetcher."""
        fetcher = CongressBillFetcher.create(
            api_key="test_key",
            output_dir="/tmp/test",
            delay=0.5,
        )
        assert isinstance(fetcher.api_client, CongressApiClient)
        assert isinstance(fetcher.bill_saver, YamlBillSaver)
        assert fetcher.api_client.delay == 0.5

    @pytest.mark.asyncio
    async def test_fetch_bill_details(self, fetcher, mock_api_client):
        """Test fetching bill details."""
        # Mock API responses
        mock_api_client.get.side_effect = [
            # Bill info response
            {
                "bill": {
                    "congress": 118,
                    "type": "hr",
                    "number": 1,
                    "title": "Test Bill",
                    "introducedDate": "2023-01-09",
                    "latestAction": {"text": "Referred to committee", "actionDate": "2023-01-09"},
                }
            },
            # Actions response
            {
                "actions": [
                    {"actionDate": "2023-01-09", "text": "Referred to committee"},
                ]
            },
        ]

        bill = await fetcher.fetch_bill_details(118, "hr", 1)

        assert bill is not None
        assert bill.bill_id == "hr1-118"
        assert bill.congress == 118
        assert mock_api_client.get.call_count == 2

    @pytest.mark.asyncio
    async def test_save_bill_uses_injected_saver(self, fetcher, mock_bill_saver):
        """Test that save_bill delegates to injected saver."""
        bill = Bill(
            congress=118,
            bill_type=BillType.HR,
            bill_number=1,
            bill_id="hr1-118",
            title="Test",
            origin_chamber=Chamber.HOUSE,
            introduced_date=date(2023, 1, 9),
            status=BillStatus.INTRODUCED,
            congress_gov_url="https://congress.gov/test",
        )

        await fetcher.save_bill(bill)

        mock_bill_saver.save.assert_called_once_with(bill)

    def test_determine_status_became_law(self, fetcher):
        """Test status determination for enacted bills."""
        bill_data = {"latestAction": {"text": "Became Public Law No: 118-1."}}
        status = fetcher._determine_status(bill_data, [])
        assert status == BillStatus.BECAME_LAW

    def test_determine_status_died_in_committee(self, fetcher):
        """Test status determination for bills that died in committee."""
        # Bill from past congress (117) that was referred but not reported
        bill_data = {"congress": 117, "latestAction": {"text": "Referred to committee"}}
        actions = [{"text": "Referred to the Committee on Education"}]
        status = fetcher._determine_status(bill_data, actions)
        # Past congress + referred + not reported = died in committee
        assert status == BillStatus.DIED_IN_COMMITTEE

    def test_determine_status_current_congress_referred(self, fetcher):
        """Test that current congress bills show as referred, not dead."""
        # Bill from current congress (119) that was referred
        bill_data = {"congress": 119, "latestAction": {"text": "Referred to committee"}}
        actions = [{"text": "Referred to the Committee on Education"}]
        status = fetcher._determine_status(bill_data, actions)
        # Current congress - still active
        assert status == BillStatus.REFERRED_TO_COMMITTEE

    def test_determine_status_passed_both(self, fetcher):
        """Test status determination for bills passed both chambers."""
        bill_data = {"latestAction": {"text": "Sent to Senate"}}
        actions = [
            {"text": "Passed House"},
            {"text": "Passed Senate"},
        ]
        status = fetcher._determine_status(bill_data, actions)
        assert status == BillStatus.PASSED_BOTH
