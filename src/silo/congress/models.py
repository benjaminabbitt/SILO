"""Models for congressional bills."""

from enum import Enum
from typing import Optional, ClassVar
from datetime import date
from pydantic import BaseModel, Field


class Chamber(str, Enum):
    """Congressional chamber."""

    HOUSE = "house"
    SENATE = "senate"


class BillType(str, Enum):
    """Types of congressional bills."""

    HR = "hr"  # House Bill
    S = "s"  # Senate Bill
    HJRES = "hjres"  # House Joint Resolution
    SJRES = "sjres"  # Senate Joint Resolution
    HCONRES = "hconres"  # House Concurrent Resolution
    SCONRES = "sconres"  # Senate Concurrent Resolution
    HRES = "hres"  # House Simple Resolution
    SRES = "sres"  # Senate Simple Resolution


class BillStatus(str, Enum):
    """Resolution status of a bill."""

    INTRODUCED = "introduced"
    REFERRED_TO_COMMITTEE = "referred_to_committee"
    REPORTED_BY_COMMITTEE = "reported_by_committee"
    PASSED_HOUSE = "passed_house"
    PASSED_SENATE = "passed_senate"
    PASSED_BOTH = "passed_both"
    SENT_TO_PRESIDENT = "sent_to_president"
    BECAME_LAW = "became_law"
    VETOED = "vetoed"
    VETO_OVERRIDDEN = "veto_overridden"
    DIED_IN_COMMITTEE = "died_in_committee"
    DIED_ON_FLOOR = "died_on_floor"
    FAILED_PASSAGE = "failed_passage"
    WITHDRAWN = "withdrawn"
    UNKNOWN = "unknown"


class BillAction(BaseModel):
    """A single action taken on a bill."""

    date: date
    text: str
    action_type: Optional[str] = None
    chamber: Optional[Chamber] = None


class BillSponsor(BaseModel):
    """Bill sponsor information."""

    name: str
    party: Optional[str] = None
    state: Optional[str] = None
    district: Optional[str] = None
    bioguide_id: Optional[str] = None


class Bill(BaseModel):
    """A congressional bill."""

    # Identifiers
    congress: int = Field(description="Congress number (e.g., 114 for 114th Congress)")
    bill_type: BillType
    bill_number: int
    bill_id: str = Field(description="Full bill ID (e.g., 'hr1-114')")

    # Basic info
    title: str
    short_title: Optional[str] = None
    official_title: Optional[str] = None

    # Chamber and dates
    origin_chamber: Chamber
    introduced_date: date
    last_action_date: Optional[date] = None

    # Status
    status: BillStatus
    latest_action: Optional[str] = None

    # Sponsor info
    sponsor: Optional[BillSponsor] = None
    cosponsors_count: int = 0

    # Content
    summary: Optional[str] = None
    subjects: list[str] = Field(default_factory=list)
    policy_area: Optional[str] = None

    # Actions history
    actions: list[BillAction] = Field(default_factory=list)

    # Links
    congress_gov_url: str
    gpo_url: Optional[str] = None
    text_url: Optional[str] = None

    # Metadata
    committees: list[str] = Field(default_factory=list)
    related_bills: list[str] = Field(default_factory=list)

    @property
    def full_title(self) -> str:
        """Get the most descriptive title available."""
        return self.short_title or self.official_title or self.title

    @property
    def chamber_prefix(self) -> str:
        """Get display prefix (H.R. or S.)."""
        prefixes = {
            BillType.HR: "H.R.",
            BillType.S: "S.",
            BillType.HJRES: "H.J.Res.",
            BillType.SJRES: "S.J.Res.",
            BillType.HCONRES: "H.Con.Res.",
            BillType.SCONRES: "S.Con.Res.",
            BillType.HRES: "H.Res.",
            BillType.SRES: "S.Res.",
        }
        return prefixes.get(self.bill_type, self.bill_type.value.upper())

    @property
    def display_number(self) -> str:
        """Get display number (e.g., 'H.R. 1')."""
        return f"{self.chamber_prefix} {self.bill_number}"

    def to_yaml_dict(self) -> dict:
        """Convert to dictionary suitable for YAML serialization."""
        data = {
            "bill_id": self.bill_id,
            "congress": self.congress,
            "bill_type": self.bill_type.value,
            "bill_number": self.bill_number,
            "display_number": self.display_number,
            "title": self.title,
            "short_title": self.short_title,
            "official_title": self.official_title,
            "origin_chamber": self.origin_chamber.value,
            "introduced_date": self.introduced_date.isoformat(),
            "status": self.status.value,
            "latest_action": self.latest_action,
            "last_action_date": self.last_action_date.isoformat() if self.last_action_date else None,
            "summary": self.summary,
            "policy_area": self.policy_area,
            "subjects": self.subjects,
            "committees": self.committees,
            "cosponsors_count": self.cosponsors_count,
            "links": {
                "congress_gov": self.congress_gov_url,
                "gpo": self.gpo_url,
                "text": self.text_url,
            },
            "related_bills": self.related_bills,
        }

        if self.sponsor:
            data["sponsor"] = {
                "name": self.sponsor.name,
                "party": self.sponsor.party,
                "state": self.sponsor.state,
                "district": self.sponsor.district,
                "bioguide_id": self.sponsor.bioguide_id,
            }

        if self.actions:
            data["actions"] = [
                {
                    "date": action.date.isoformat(),
                    "text": action.text,
                    "type": action.action_type,
                    "chamber": action.chamber.value if action.chamber else None,
                }
                for action in self.actions
            ]

        return data


# Congress number to year mapping
CONGRESS_YEARS: dict[int, tuple[int, int]] = {
    114: (2015, 2016),  # 114th Congress
    115: (2017, 2018),  # 115th Congress
    116: (2019, 2020),  # 116th Congress
    117: (2021, 2022),  # 117th Congress
    118: (2023, 2024),  # 118th Congress
    119: (2025, 2026),  # 119th Congress (current)
}


def get_congress_for_year(year: int) -> int:
    """Get the Congress number for a given year."""
    for congress, (start, end) in CONGRESS_YEARS.items():
        if start <= year <= end:
            return congress
    raise ValueError(f"No Congress found for year {year}")


def get_congresses_for_range(start_year: int, end_year: int) -> list[int]:
    """Get all Congress numbers for a year range."""
    congresses = set()
    for year in range(start_year, end_year + 1):
        try:
            congresses.add(get_congress_for_year(year))
        except ValueError:
            continue
    return sorted(congresses)
