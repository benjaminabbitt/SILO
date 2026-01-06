"""SILO Calculator service."""

from typing import Optional
from silo.domain.models import Regulation, SILOScore, LeverageComponents, OppositionComponents


class SILOCalculator:
    """
    Service for calculating SILO scores.

    The Favoritism Index F = (S/I) × (L/O) measures a regulation's vulnerability to capture.
    """

    # Lobbying expenditure brackets for L_lobby scoring
    LOBBY_BRACKETS = [
        (50_000_000, 10),  # $50M+ = 10
        (20_000_000, 9),
        (10_000_000, 8),
        (5_000_000, 7),
        (2_000_000, 6),
        (1_000_000, 5),
        (500_000, 4),
        (250_000, 3),
        (100_000, 2),
        (0, 1),  # <$100K = 1
    ]

    # Beneficiary size brackets for L_size scoring (smaller = higher score)
    SIZE_BRACKETS = [
        (100, 10),  # <100 = 10
        (500, 9),
        (1_000, 8),
        (5_000, 7),
        (10_000, 6),
        (50_000, 5),
        (100_000, 4),
        (500_000, 3),
        (1_000_000, 2),
        (float("inf"), 1),  # >1M = 1
    ]

    def calculate(self, regulation: Regulation) -> SILOScore:
        """
        Calculate the SILO score for a regulation.

        Args:
            regulation: The regulation to analyze

        Returns:
            SILOScore containing all metrics and classification
        """
        return SILOScore.from_regulation(regulation)

    def score_lobbying(self, expenditure: float) -> float:
        """
        Convert lobbying expenditure to L_lobby score (1-10).

        Args:
            expenditure: Annual lobbying expenditure in dollars

        Returns:
            Score from 1-10
        """
        for threshold, score in self.LOBBY_BRACKETS:
            if expenditure >= threshold:
                return score
        return 1

    def score_beneficiary_size(self, count: int) -> float:
        """
        Convert beneficiary count to L_size score (1-10, smaller = higher).

        Args:
            count: Number of beneficiaries

        Returns:
            Score from 1-10
        """
        for threshold, score in self.SIZE_BRACKETS:
            if count < threshold:
                return score
        return 1

    def score_revolving_door(self, percentage: float) -> float:
        """
        Convert revolving door percentage to L_revdoor score (1-10).

        Args:
            percentage: Percentage of lobbyists with prior government employment (0-100)

        Returns:
            Score from 1-10
        """
        # Linear scaling: 0% = 1, 100% = 10
        return max(1, min(10, 1 + (percentage / 100) * 9))

    def score_geographic_concentration(self, hhi: float) -> float:
        """
        Convert geographic HHI to L_geo score (1-10).

        Args:
            hhi: Herfindahl-Hirschman Index (0-10000)

        Returns:
            Score from 1-10
        """
        # Linear scaling: 0 = 1, 2500+ (highly concentrated) = 10
        return max(1, min(10, 1 + (hhi / 2500) * 9))

    def score_opposition_organization(self, budget: float) -> float:
        """
        Convert opposition organization budget to O_org score (1-10).

        Args:
            budget: Annual budget of dedicated opposition groups

        Returns:
            Score from 1-10
        """
        # Use similar brackets to lobbying
        for threshold, score in self.LOBBY_BRACKETS:
            if budget >= threshold:
                return score
        return 1

    def score_salience(self, media_mentions: int, relative_to_baseline: Optional[float] = None) -> float:
        """
        Convert media visibility to O_salience score (1-10).

        Args:
            media_mentions: Count of media mentions in recent period
            relative_to_baseline: Optional ratio to baseline topic coverage

        Returns:
            Score from 1-10
        """
        if relative_to_baseline is not None:
            # Score based on relative visibility
            return max(1, min(10, relative_to_baseline * 5))

        # Absolute bracket scoring
        salience_brackets = [
            (10000, 10),
            (5000, 9),
            (2000, 8),
            (1000, 7),
            (500, 6),
            (200, 5),
            (100, 4),
            (50, 3),
            (20, 2),
            (0, 1),
        ]
        for threshold, score in salience_brackets:
            if media_mentions >= threshold:
                return score
        return 1

    def build_leverage_components(
        self,
        lobbying_expenditure: float,
        beneficiary_count: int,
        revolving_door_pct: float,
        geographic_hhi: float,
    ) -> LeverageComponents:
        """
        Build LeverageComponents from raw data.

        Args:
            lobbying_expenditure: Annual lobbying spend in dollars
            beneficiary_count: Number of beneficiaries
            revolving_door_pct: Percentage with government background
            geographic_hhi: Herfindahl-Hirschman Index for geographic concentration

        Returns:
            LeverageComponents instance
        """
        return LeverageComponents(
            lobby=self.score_lobbying(lobbying_expenditure),
            size=self.score_beneficiary_size(beneficiary_count),
            revolving_door=self.score_revolving_door(revolving_door_pct),
            geographic_concentration=self.score_geographic_concentration(geographic_hhi),
        )

    def build_opposition_components(
        self,
        organization_budget: float,
        lobbying_expenditure: float,
        media_mentions: int,
        has_preexisting_org: bool,
    ) -> OppositionComponents:
        """
        Build OppositionComponents from raw data.

        Args:
            organization_budget: Budget of dedicated opposition groups
            lobbying_expenditure: Consumer/public interest lobbying
            media_mentions: Media visibility count
            has_preexisting_org: Whether pre-existing infrastructure exists

        Returns:
            OppositionComponents instance
        """
        return OppositionComponents(
            organization=self.score_opposition_organization(organization_budget),
            lobby=self.score_lobbying(lobbying_expenditure),
            salience=self.score_salience(media_mentions),
            preexisting_infrastructure=5.0 if has_preexisting_org else 1.0,
        )
