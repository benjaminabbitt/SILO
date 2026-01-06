"""Congressional bill fetcher using Congress.gov API."""

import asyncio
import logging
import random
from pathlib import Path
from datetime import date, datetime
from typing import Any, Optional, AsyncIterator, ClassVar, Protocol
import httpx
import yaml

from silo.congress.models import (
    Bill,
    BillStatus,
    BillType,
    Chamber,
    BillAction,
    BillSponsor,
    get_congresses_for_range,
)
from silo.services.interfaces import HttpClient, IdentifiedHttpClient

logger = logging.getLogger(__name__)


class RateLimitConfig:
    """Configuration constants for rate limiting."""

    # Congress.gov API allows 5,000 requests/hour = ~1.4 requests/second
    # We use conservative defaults to avoid hitting limits
    REQUESTS_PER_HOUR: ClassVar[int] = 5000
    DEFAULT_DELAY: ClassVar[float] = 0.75  # ~4,800 requests/hour max

    # Exponential backoff configuration
    INITIAL_BACKOFF: ClassVar[float] = 1.0
    MAX_BACKOFF: ClassVar[float] = 300.0  # 5 minutes max
    BACKOFF_MULTIPLIER: ClassVar[float] = 2.0
    BACKOFF_JITTER: ClassVar[float] = 0.1  # 10% jitter
    MAX_RETRIES: ClassVar[int] = 5


class BillSaverProtocol(Protocol):
    """Protocol for bill saver (IoC interface)."""

    async def save(self, bill: Bill) -> Path:
        """Save a bill and return the path."""
        ...


class YamlBillSaver:
    """Saves bills to YAML files."""

    def __init__(self, output_dir: str | Path):
        self.output_dir = Path(output_dir)

    async def save(self, bill: Bill) -> Path:
        """Save a bill to a YAML file."""
        # Create directory structure: corpus/2015-2025/{congress}/{bill_type}/
        congress_dir = self.output_dir / str(bill.congress) / bill.bill_type.value
        congress_dir.mkdir(parents=True, exist_ok=True)

        # File name: {bill_type}{number}.yaml
        file_path = congress_dir / f"{bill.bill_type.value}{bill.bill_number}.yaml"

        with open(file_path, "w") as f:
            yaml.dump(bill.to_yaml_dict(), f, default_flow_style=False, allow_unicode=True, sort_keys=False)

        return file_path


class ExponentialBackoff:
    """Exponential backoff with jitter for rate limiting."""

    def __init__(
        self,
        initial: float = RateLimitConfig.INITIAL_BACKOFF,
        maximum: float = RateLimitConfig.MAX_BACKOFF,
        multiplier: float = RateLimitConfig.BACKOFF_MULTIPLIER,
        jitter: float = RateLimitConfig.BACKOFF_JITTER,
    ):
        self.initial = initial
        self.maximum = maximum
        self.multiplier = multiplier
        self.jitter = jitter
        self._attempt = 0

    def reset(self) -> None:
        """Reset the backoff counter."""
        self._attempt = 0

    def get_delay(self) -> float:
        """Get the next delay with jitter."""
        delay = min(self.initial * (self.multiplier ** self._attempt), self.maximum)
        # Add jitter: ± jitter%
        jitter_range = delay * self.jitter
        delay += random.uniform(-jitter_range, jitter_range)
        self._attempt += 1
        return max(0, delay)

    @property
    def attempt(self) -> int:
        """Current attempt number."""
        return self._attempt


class RateLimitedHttpClient:
    """
    HTTP client wrapper with rate limiting and exponential backoff.

    Wraps any HttpClient to add:
    - Minimum delay between requests
    - Exponential backoff on 429 responses
    - Retry logic for transient errors
    """

    def __init__(
        self,
        http_client: HttpClient,
        delay: float = RateLimitConfig.DEFAULT_DELAY,
        max_retries: int = RateLimitConfig.MAX_RETRIES,
    ):
        """
        Initialize rate-limited client wrapper.

        Args:
            http_client: Underlying HTTP client (IoC)
            delay: Minimum seconds between requests
            max_retries: Maximum retry attempts
        """
        self._client = http_client
        self.delay = delay
        self.max_retries = max_retries
        self._last_request_time = 0.0
        self._backoff = ExponentialBackoff()

    async def close(self) -> None:
        """Close the underlying HTTP client."""
        await self._client.close()

    async def get(self, url: str, params: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        """
        Make a rate-limited GET request with exponential backoff.

        Args:
            url: URL path (relative to base URL)
            params: Query parameters

        Returns:
            JSON response as dictionary

        Raises:
            httpx.HTTPStatusError: On non-retryable HTTP errors
            RuntimeError: After max retries exceeded
        """
        for attempt in range(self.max_retries):
            # Enforce minimum delay between requests
            now = asyncio.get_event_loop().time()
            elapsed = now - self._last_request_time
            if elapsed < self.delay:
                await asyncio.sleep(self.delay - elapsed)

            try:
                response = await self._client.get(url, params=params)
                self._last_request_time = asyncio.get_event_loop().time()

                if response.status_code == 429:
                    # Rate limited - apply exponential backoff
                    backoff_delay = self._backoff.get_delay()
                    logger.warning(
                        f"Rate limited (429). Attempt {attempt + 1}/{self.max_retries}. "
                        f"Backing off for {backoff_delay:.1f}s"
                    )
                    await asyncio.sleep(backoff_delay)
                    continue

                response.raise_for_status()
                self._backoff.reset()  # Reset backoff on success
                return response.json()

            except httpx.HTTPStatusError as e:
                if e.response.status_code == 429:
                    backoff_delay = self._backoff.get_delay()
                    logger.warning(f"Rate limited. Backing off for {backoff_delay:.1f}s")
                    await asyncio.sleep(backoff_delay)
                    continue
                raise

            except (httpx.TimeoutException, httpx.ConnectError) as e:
                # Network errors - apply backoff
                backoff_delay = self._backoff.get_delay()
                logger.warning(
                    f"Network error: {e}. Attempt {attempt + 1}/{self.max_retries}. "
                    f"Backing off for {backoff_delay:.1f}s"
                )
                await asyncio.sleep(backoff_delay)
                continue

        raise RuntimeError(f"Max retries ({self.max_retries}) exceeded for {url}")


class CongressApiClient:
    """
    Congress.gov API client with rate limiting and backoff.

    This is a convenience class that combines IdentifiedHttpClient
    with RateLimitedHttpClient for the Congress.gov API.
    """

    BASE_URL = "https://api.congress.gov/v3"

    def __init__(
        self,
        http_client: HttpClient,
        delay: float = RateLimitConfig.DEFAULT_DELAY,
        max_retries: int = RateLimitConfig.MAX_RETRIES,
    ):
        """
        Initialize Congress API client with injected HTTP client.

        Args:
            http_client: HTTP client for making requests (IoC)
            delay: Minimum seconds between requests
            max_retries: Maximum retry attempts
        """
        self._rate_limited = RateLimitedHttpClient(
            http_client=http_client,
            delay=delay,
            max_retries=max_retries,
        )
        # Keep reference for direct access if needed
        self.delay = delay
        self.max_retries = max_retries

    @classmethod
    def create(
        cls,
        api_key: str,
        delay: float = RateLimitConfig.DEFAULT_DELAY,
        max_retries: int = RateLimitConfig.MAX_RETRIES,
    ) -> "CongressApiClient":
        """
        Factory method to create client with default HTTP implementation.

        Args:
            api_key: Congress.gov API key
            delay: Minimum seconds between requests
            max_retries: Maximum retry attempts

        Returns:
            Configured CongressApiClient instance
        """
        http_client = IdentifiedHttpClient(
            base_url=cls.BASE_URL,
            api_key=api_key,
            api_key_param="api_key",
            user_agent="SILO-Framework/0.1.0 (Congress.gov Bill Fetcher)",
            timeout=30.0,
        )
        return cls(http_client=http_client, delay=delay, max_retries=max_retries)

    async def close(self) -> None:
        """Close the HTTP client."""
        await self._rate_limited.close()

    async def get(self, url: str, params: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        """Make a rate-limited GET request."""
        return await self._rate_limited.get(url, params)


class CongressBillFetcher:
    """
    Fetcher for congressional bills from Congress.gov API.

    API Documentation: https://github.com/LibraryOfCongress/api.congress.gov
    Rate limit: 5,000 requests per hour (increased from 1,000 in March 2024)
    """

    # Bill types to fetch
    BILL_TYPES: ClassVar[list[str]] = ["hr", "s", "hjres", "sjres", "hconres", "sconres", "hres", "sres"]

    def __init__(
        self,
        api_client: CongressApiClient,
        bill_saver: BillSaverProtocol,
    ):
        """
        Initialize the fetcher with injected dependencies (IoC).

        Args:
            api_client: HTTP client for API requests
            bill_saver: Saver for persisting bills
        """
        self.api_client = api_client
        self.bill_saver = bill_saver

    @classmethod
    def create(
        cls,
        api_key: str,
        output_dir: str = "corpus/2015-2025",
        delay: float = RateLimitConfig.DEFAULT_DELAY,
    ) -> "CongressBillFetcher":
        """
        Factory method to create a fetcher with default implementations.

        Args:
            api_key: Congress.gov API key
            output_dir: Directory to save YAML files
            delay: Seconds between API requests

        Returns:
            Configured CongressBillFetcher instance
        """
        api_client = CongressApiClient.create(api_key=api_key, delay=delay)
        bill_saver = YamlBillSaver(output_dir=output_dir)
        return cls(api_client=api_client, bill_saver=bill_saver)

    async def close(self) -> None:
        """Close the API client."""
        await self.api_client.close()

    def _determine_status(self, bill_data: dict, actions: list[dict]) -> BillStatus:
        """Determine bill status from actions and metadata."""
        latest_action = bill_data.get("latestAction", {}).get("text", "").lower()

        # Check for final statuses first
        if "became public law" in latest_action or "became private law" in latest_action:
            return BillStatus.BECAME_LAW
        if "vetoed" in latest_action and "override" not in latest_action:
            return BillStatus.VETOED
        if "veto overridden" in latest_action:
            return BillStatus.VETO_OVERRIDDEN
        if "presented to president" in latest_action:
            return BillStatus.SENT_TO_PRESIDENT

        # Check passage
        passed_house = any("passed house" in a.get("text", "").lower() for a in actions)
        passed_senate = any("passed senate" in a.get("text", "").lower() for a in actions)

        if passed_house and passed_senate:
            return BillStatus.PASSED_BOTH
        if passed_house:
            return BillStatus.PASSED_HOUSE
        if passed_senate:
            return BillStatus.PASSED_SENATE

        # Check committee status
        reported = any("reported" in a.get("text", "").lower() for a in actions)
        referred = any("referred to" in a.get("text", "").lower() for a in actions)

        # Check if bill is from a past congress (died) BEFORE returning intermediate statuses
        congress = bill_data.get("congress", 0)
        current_congress = 119  # 2025-2026
        if congress < current_congress:
            # Past congress - bill died if it didn't pass
            if referred and not reported:
                return BillStatus.DIED_IN_COMMITTEE
            elif reported and not (passed_house or passed_senate):
                return BillStatus.DIED_ON_FLOOR
            elif not (passed_house or passed_senate):
                # Introduced but never referred or passed
                return BillStatus.DIED_IN_COMMITTEE

        # Current congress - return intermediate status
        if reported:
            return BillStatus.REPORTED_BY_COMMITTEE
        if referred:
            return BillStatus.REFERRED_TO_COMMITTEE

        return BillStatus.INTRODUCED

    def _parse_date(self, date_str: Optional[str]) -> Optional[date]:
        """Parse date string from API."""
        if not date_str:
            return None
        try:
            # Handle different formats
            for fmt in ["%Y-%m-%d", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S"]:
                try:
                    return datetime.strptime(date_str.split("T")[0], "%Y-%m-%d").date()
                except ValueError:
                    continue
            return None
        except Exception:
            return None

    def _parse_bill(self, bill_data: dict, actions: list[dict]) -> Bill:
        """Parse API response into Bill model."""
        bill_type_str = bill_data.get("type", "hr").lower()
        bill_type = BillType(bill_type_str)

        # Determine chamber from bill type
        origin_chamber = Chamber.HOUSE if bill_type_str.startswith("h") else Chamber.SENATE

        # Parse sponsor
        sponsor = None
        sponsors_data = bill_data.get("sponsors", [])
        if sponsors_data:
            s = sponsors_data[0]
            sponsor = BillSponsor(
                name=s.get("fullName", s.get("name", "Unknown")),
                party=s.get("party"),
                state=s.get("state"),
                district=s.get("district"),
                bioguide_id=s.get("bioguideId"),
            )

        # Parse actions
        bill_actions = []
        for action in actions:
            action_date = self._parse_date(action.get("actionDate"))
            if action_date:
                action_chamber = None
                if action.get("sourceSystem", {}).get("name", "").lower() == "house":
                    action_chamber = Chamber.HOUSE
                elif action.get("sourceSystem", {}).get("name", "").lower() == "senate":
                    action_chamber = Chamber.SENATE

                bill_actions.append(
                    BillAction(
                        date=action_date,
                        text=action.get("text", ""),
                        action_type=action.get("type"),
                        chamber=action_chamber,
                    )
                )

        # Build URLs
        congress = bill_data.get("congress", 0)
        bill_number = bill_data.get("number", 0)
        congress_gov_url = f"https://www.congress.gov/bill/{congress}th-congress/{origin_chamber.value}-bill/{bill_number}"

        return Bill(
            congress=congress,
            bill_type=bill_type,
            bill_number=bill_number,
            bill_id=f"{bill_type_str}{bill_number}-{congress}",
            title=bill_data.get("title", ""),
            short_title=bill_data.get("shortTitle"),
            official_title=bill_data.get("officialTitle"),
            origin_chamber=origin_chamber,
            introduced_date=self._parse_date(bill_data.get("introducedDate")) or date.today(),
            last_action_date=self._parse_date(bill_data.get("latestAction", {}).get("actionDate")),
            status=self._determine_status(bill_data, actions),
            latest_action=bill_data.get("latestAction", {}).get("text"),
            sponsor=sponsor,
            cosponsors_count=bill_data.get("cosponsors", {}).get("count", 0),
            summary=None,  # Fetched separately if needed
            subjects=bill_data.get("subjects", {}).get("legislativeSubjects", []),
            policy_area=bill_data.get("policyArea", {}).get("name") if bill_data.get("policyArea") else None,
            actions=bill_actions,
            congress_gov_url=congress_gov_url,
            gpo_url=bill_data.get("textVersions", {}).get("url"),
            text_url=bill_data.get("textVersions", {}).get("url"),
            committees=[c.get("name", "") for c in bill_data.get("committees", {}).get("item", [])],
            related_bills=[],
        )

    async def fetch_bill_details(self, congress: int, bill_type: str, bill_number: int) -> Optional[Bill]:
        """Fetch detailed information for a single bill."""
        try:
            # Fetch bill info (uses rate-limited client)
            url = f"/bill/{congress}/{bill_type}/{bill_number}"
            data = await self.api_client.get(url)
            bill_data = data.get("bill", {})

            # Fetch actions (uses rate-limited client)
            actions_url = f"/bill/{congress}/{bill_type}/{bill_number}/actions"
            actions_data = await self.api_client.get(actions_url, {"limit": 250})
            actions = actions_data.get("actions", [])

            return self._parse_bill(bill_data, actions)

        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                logger.debug(f"Bill not found: {congress}/{bill_type}/{bill_number}")
                return None
            logger.error(f"HTTP error fetching bill {congress}/{bill_type}/{bill_number}: {e}")
            raise
        except Exception as e:
            logger.error(f"Error fetching bill {congress}/{bill_type}/{bill_number}: {e}")
            raise

    async def fetch_bills_for_congress(
        self,
        congress: int,
        bill_type: str = "hr",
        limit: int = 250,
        offset: int = 0,
    ) -> AsyncIterator[Bill]:
        """
        Fetch bills for a specific congress and type.

        Args:
            congress: Congress number (e.g., 114)
            bill_type: Bill type (hr, s, hjres, etc.)
            limit: Number of bills per request
            offset: Starting offset

        Yields:
            Bill objects
        """
        url = f"/bill/{congress}/{bill_type}"
        current_offset = offset

        while True:
            try:
                # Uses rate-limited client with exponential backoff
                data = await self.api_client.get(
                    url, {"limit": limit, "offset": current_offset}
                )
                bills = data.get("bills", [])

                if not bills:
                    break

                for bill_summary in bills:
                    bill_number = bill_summary.get("number")
                    if bill_number:
                        bill = await self.fetch_bill_details(congress, bill_type, bill_number)
                        if bill:
                            yield bill

                # Check if there are more results
                pagination = data.get("pagination", {})
                total = pagination.get("count", 0)
                current_offset += limit

                if current_offset >= total:
                    break

                logger.info(f"Fetched {current_offset}/{total} {bill_type.upper()} bills from Congress {congress}")

            except Exception as e:
                logger.error(f"Error fetching bills: {e}")
                raise

    async def save_bill(self, bill: Bill) -> Path:
        """Save a bill using the injected saver."""
        return await self.bill_saver.save(bill)

    async def fetch_and_save_all(
        self,
        start_year: int = 2015,
        end_year: int = 2025,
        bill_types: Optional[list[str]] = None,
    ) -> int:
        """
        Fetch all bills for a year range and save to YAML files.

        Args:
            start_year: Start year (default: 2015)
            end_year: End year (default: 2025)
            bill_types: Bill types to fetch (default: all)

        Returns:
            Number of bills saved
        """
        congresses = get_congresses_for_range(start_year, end_year)
        bill_types = bill_types or self.BILL_TYPES
        total_saved = 0

        logger.info(f"Fetching bills from Congresses {congresses[0]}-{congresses[-1]}")
        logger.info(f"Bill types: {bill_types}")

        for congress in congresses:
            for bill_type in bill_types:
                logger.info(f"Fetching {bill_type.upper()} bills from Congress {congress}...")

                try:
                    async for bill in self.fetch_bills_for_congress(congress, bill_type):
                        file_path = await self.save_bill(bill)
                        total_saved += 1

                        if total_saved % 100 == 0:
                            logger.info(f"Saved {total_saved} bills total...")

                except Exception as e:
                    logger.error(f"Error processing {bill_type} bills from Congress {congress}: {e}")
                    continue

        logger.info(f"Completed! Saved {total_saved} bills")
        return total_saved


async def main():
    """Main entry point for fetching bills."""
    import os
    import argparse

    parser = argparse.ArgumentParser(description="Fetch congressional bills")
    parser.add_argument("--api-key", default=os.environ.get("CONGRESSGOV_API_KEY"), help="Congress.gov API key")
    parser.add_argument("--output-dir", default="corpus/2015-2025", help="Output directory")
    parser.add_argument("--start-year", type=int, default=2015, help="Start year")
    parser.add_argument("--end-year", type=int, default=2025, help="End year")
    parser.add_argument("--bill-types", nargs="+", default=None, help="Bill types to fetch")
    parser.add_argument("--delay", type=float, default=RateLimitConfig.DEFAULT_DELAY, help="Seconds between requests")
    parser.add_argument("-v", "--verbose", action="store_true", help="Verbose output")

    args = parser.parse_args()

    if not args.api_key:
        print("Error: Congress.gov API key required")
        print("Set CONGRESSGOV_API_KEY environment variable or use --api-key")
        print("Get a free API key at: https://api.congress.gov/sign-up/")
        return 1

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
    )

    # Use factory method to create fetcher with IoC
    fetcher = CongressBillFetcher.create(
        api_key=args.api_key,
        output_dir=args.output_dir,
        delay=args.delay,
    )

    try:
        count = await fetcher.fetch_and_save_all(
            start_year=args.start_year,
            end_year=args.end_year,
            bill_types=args.bill_types,
        )
        print(f"Successfully fetched {count} bills")
        return 0
    finally:
        await fetcher.close()


if __name__ == "__main__":
    asyncio.run(main())
