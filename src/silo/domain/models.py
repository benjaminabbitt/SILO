"""Domain models for the SILO framework."""

from enum import Enum
from typing import ClassVar, Optional
from pydantic import BaseModel, Field


class FavorismClassification(str, Enum):
    """Classification based on Favoritism Index thresholds."""

    CERTAIN_CAPTURE = "certain_capture"  # F > 100,000
    HIGHLY_LIKELY_CAPTURE = "highly_likely_capture"  # F 50,000-100,000
    LIKELY_CAPTURE = "likely_capture"  # F 10,000-50,000
    CONTESTED = "contested"  # F 100-10,000
    REFORM_POSSIBLE = "reform_possible"  # F < 100


class SILOThresholds:
    """Named constants for SILO classification thresholds."""

    CERTAIN_CAPTURE: ClassVar[float] = 100_000
    HIGHLY_LIKELY_CAPTURE: ClassVar[float] = 50_000
    LIKELY_CAPTURE: ClassVar[float] = 10_000
    CONTESTED: ClassVar[float] = 100


class LeverageWeights:
    """Weight constants for Leverage (L) calculation."""

    LOBBY: ClassVar[float] = 0.35
    SIZE: ClassVar[float] = 0.25
    REVOLVING_DOOR: ClassVar[float] = 0.20
    GEOGRAPHIC: ClassVar[float] = 0.20


class OppositionWeights:
    """Weight constants for Opposition (O) calculation."""

    ORGANIZATION: ClassVar[float] = 0.35
    LOBBY: ClassVar[float] = 0.30
    SALIENCE: ClassVar[float] = 0.20
    PREEXISTING: ClassVar[float] = 0.15


class LeverageComponents(BaseModel):
    """
    Components that measure beneficiary organizational capacity (L).

    L = 0.35 × L_lobby + 0.25 × L_size + 0.20 × L_revdoor + 0.20 × L_geo
    """

    lobby: float = Field(ge=1, le=10, description="Lobbying expenditure score (1-10)")
    size: float = Field(ge=1, le=10, description="Beneficiary group size score (1-10, smaller=higher)")
    revolving_door: float = Field(ge=1, le=10, description="Revolving door penetration score (1-10)")
    geographic_concentration: float = Field(ge=1, le=10, description="Geographic concentration score (1-10)")

    @property
    def weighted_score(self) -> float:
        """Calculate weighted leverage score."""
        return (
            LeverageWeights.LOBBY * self.lobby
            + LeverageWeights.SIZE * self.size
            + LeverageWeights.REVOLVING_DOOR * self.revolving_door
            + LeverageWeights.GEOGRAPHIC * self.geographic_concentration
        )


class OppositionComponents(BaseModel):
    """
    Components that measure cost-bearer organizational capacity (O).

    O = 0.35 × O_org + 0.30 × O_lobby + 0.20 × O_salience + 0.15 × O_preexist
    """

    organization: float = Field(ge=1, le=10, description="Dedicated opposition group budget score (1-10)")
    lobby: float = Field(ge=1, le=10, description="Consumer/public interest lobbying score (1-10)")
    salience: float = Field(ge=1, le=10, description="Issue visibility to general public (1-10)")
    preexisting_infrastructure: float = Field(ge=1, le=10, description="Pre-existing mobilization infrastructure (1-10)")

    @property
    def weighted_score(self) -> float:
        """Calculate weighted opposition score."""
        return (
            OppositionWeights.ORGANIZATION * self.organization
            + OppositionWeights.LOBBY * self.lobby
            + OppositionWeights.SALIENCE * self.salience
            + OppositionWeights.PREEXISTING * self.preexisting_infrastructure
        )


class Regulation(BaseModel):
    """A regulation to be analyzed using the SILO framework."""

    name: str = Field(description="Name of the regulation")
    description: Optional[str] = Field(default=None, description="Description of the regulation")

    # Stakes (S) - Per-beneficiary gain
    total_annual_cost: float = Field(gt=0, description="Total annual cost/transfer in dollars")
    num_beneficiaries: int = Field(gt=0, description="Number of beneficiaries")

    # Impact (I) - Per-cost-bearer harm
    num_cost_bearers: int = Field(gt=0, description="Number of cost-bearers")

    # Leverage (L) components
    leverage: LeverageComponents

    # Opposition (O) components
    opposition: OppositionComponents

    @property
    def stakes(self) -> float:
        """Calculate per-beneficiary stakes (S)."""
        return self.total_annual_cost / self.num_beneficiaries

    @property
    def impact(self) -> float:
        """Calculate per-cost-bearer impact (I)."""
        return self.total_annual_cost / self.num_cost_bearers

    @property
    def stakes_ratio(self) -> float:
        """Calculate S/I ratio."""
        return self.stakes / self.impact

    @property
    def leverage_score(self) -> float:
        """Get weighted leverage score (L)."""
        return self.leverage.weighted_score

    @property
    def opposition_score(self) -> float:
        """Get weighted opposition score (O)."""
        return self.opposition.weighted_score

    @property
    def power_ratio(self) -> float:
        """Calculate L/O ratio."""
        return self.leverage_score / self.opposition_score


class SILOScore(BaseModel):
    """The complete SILO analysis result."""

    regulation_name: str
    stakes: float = Field(description="Per-beneficiary gain (S)")
    impact: float = Field(description="Per-cost-bearer harm (I)")
    stakes_ratio: float = Field(description="S/I ratio")
    leverage: float = Field(description="Beneficiary organizational capacity (L)")
    opposition: float = Field(description="Cost-bearer organizational capacity (O)")
    power_ratio: float = Field(description="L/O ratio")
    favoritism_index: float = Field(description="F = (S/I) × (L/O)")
    classification: FavorismClassification

    @classmethod
    def from_regulation(cls, regulation: Regulation) -> "SILOScore":
        """Create a SILOScore from a Regulation."""
        stakes_ratio = regulation.stakes_ratio
        power_ratio = regulation.power_ratio
        favoritism_index = stakes_ratio * power_ratio

        return cls(
            regulation_name=regulation.name,
            stakes=regulation.stakes,
            impact=regulation.impact,
            stakes_ratio=stakes_ratio,
            leverage=regulation.leverage_score,
            opposition=regulation.opposition_score,
            power_ratio=power_ratio,
            favoritism_index=favoritism_index,
            classification=cls._classify(favoritism_index),
        )

    @staticmethod
    def _classify(f: float) -> FavorismClassification:
        """Classify based on Favoritism Index thresholds."""
        if f > SILOThresholds.CERTAIN_CAPTURE:
            return FavorismClassification.CERTAIN_CAPTURE
        elif f > SILOThresholds.HIGHLY_LIKELY_CAPTURE:
            return FavorismClassification.HIGHLY_LIKELY_CAPTURE
        elif f > SILOThresholds.LIKELY_CAPTURE:
            return FavorismClassification.LIKELY_CAPTURE
        elif f > SILOThresholds.CONTESTED:
            return FavorismClassification.CONTESTED
        else:
            return FavorismClassification.REFORM_POSSIBLE
