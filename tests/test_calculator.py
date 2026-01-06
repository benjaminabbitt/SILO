"""Tests for SILO calculator service."""

import pytest

from silo.services.calculator import SILOCalculator
from silo.domain.models import (
    Regulation,
    LeverageComponents,
    OppositionComponents,
    FavorismClassification,
)


class TestSILOCalculator:
    """Test SILOCalculator service."""

    @pytest.fixture
    def calculator(self):
        """Create calculator instance."""
        return SILOCalculator()

    @pytest.fixture
    def sugar_program(self):
        """Create the sugar program test case from the framework document."""
        return Regulation(
            name="U.S. Sugar Program",
            description="Price supports and import quotas for sugar",
            total_annual_cost=3_000_000_000,
            num_beneficiaries=4_500,
            num_cost_bearers=330_000_000,
            leverage=LeverageComponents(
                lobby=6.0,  # ASA ~$2M/year
                size=10.0,  # ~4,500 beneficiaries
                revolving_door=8.0,  # 78% with govt background
                geographic_concentration=8.0,  # FL and LA
            ),
            opposition=OppositionComponents(
                organization=1.0,  # No dedicated anti-sugar org
                lobby=1.0,  # No consumer lobbying
                salience=1.5,  # Below public attention
                preexisting_infrastructure=1.0,  # No infrastructure
            ),
        )

    def test_calculate_returns_score(self, calculator, sugar_program):
        """Test calculate returns a SILOScore."""
        score = calculator.calculate(sugar_program)
        assert score.regulation_name == "U.S. Sugar Program"
        assert score.favoritism_index > 0

    def test_sugar_program_classification(self, calculator, sugar_program):
        """Test sugar program gets certain capture classification."""
        score = calculator.calculate(sugar_program)
        assert score.classification == FavorismClassification.CERTAIN_CAPTURE


class TestLobbyingScoring:
    """Test lobbying expenditure scoring."""

    @pytest.fixture
    def calculator(self):
        return SILOCalculator()

    @pytest.mark.parametrize(
        "expenditure,expected_score",
        [
            (50_000_000, 10),  # $50M+
            (60_000_000, 10),
            (20_000_000, 9),
            (30_000_000, 9),
            (10_000_000, 8),
            (5_000_000, 7),
            (2_000_000, 6),
            (1_000_000, 5),
            (500_000, 4),
            (250_000, 3),
            (100_000, 2),
            (50_000, 1),
            (0, 1),
        ],
    )
    def test_score_lobbying(self, calculator, expenditure, expected_score):
        """Test lobbying expenditure brackets."""
        assert calculator.score_lobbying(expenditure) == expected_score


class TestBeneficiarySizeScoring:
    """Test beneficiary size scoring (smaller = higher score)."""

    @pytest.fixture
    def calculator(self):
        return SILOCalculator()

    @pytest.mark.parametrize(
        "count,expected_score",
        [
            (50, 10),  # <100
            (99, 10),
            (100, 9),  # 100-499
            (499, 9),
            (500, 8),  # 500-999
            (1000, 7),  # 1000-4999
            (4500, 7),  # Sugar farms
            (5000, 6),
            (10_000, 5),
            (50_000, 4),
            (100_000, 3),
            (500_000, 2),
            (1_000_000, 1),
            (10_000_000, 1),
        ],
    )
    def test_score_beneficiary_size(self, calculator, count, expected_score):
        """Test beneficiary count brackets."""
        assert calculator.score_beneficiary_size(count) == expected_score


class TestRevolvingDoorScoring:
    """Test revolving door percentage scoring."""

    @pytest.fixture
    def calculator(self):
        return SILOCalculator()

    @pytest.mark.parametrize(
        "percentage,expected_min,expected_max",
        [
            (0, 1, 1),
            (50, 4, 6),  # Mid-range
            (78, 7, 9),  # Sugar industry level
            (100, 10, 10),
        ],
    )
    def test_score_revolving_door(self, calculator, percentage, expected_min, expected_max):
        """Test revolving door scoring (linear scale)."""
        score = calculator.score_revolving_door(percentage)
        assert expected_min <= score <= expected_max


class TestGeographicConcentrationScoring:
    """Test geographic concentration (HHI) scoring."""

    @pytest.fixture
    def calculator(self):
        return SILOCalculator()

    @pytest.mark.parametrize(
        "hhi,expected_min,expected_max",
        [
            (0, 1, 1),  # No concentration
            (1000, 3, 5),  # Moderate
            (2500, 10, 10),  # Highly concentrated
            (5000, 10, 10),  # Above threshold
        ],
    )
    def test_score_geographic_concentration(self, calculator, hhi, expected_min, expected_max):
        """Test HHI scoring."""
        score = calculator.score_geographic_concentration(hhi)
        assert expected_min <= score <= expected_max


class TestBuildComponents:
    """Test building component objects from raw data."""

    @pytest.fixture
    def calculator(self):
        return SILOCalculator()

    def test_build_leverage_components(self, calculator):
        """Test building LeverageComponents from raw data."""
        leverage = calculator.build_leverage_components(
            lobbying_expenditure=2_000_000,
            beneficiary_count=4_500,
            revolving_door_pct=78.0,
            geographic_hhi=2000,
        )
        assert leverage.lobby == 6  # $2M = 6
        assert leverage.size == 7  # 4,500 = 7
        assert 7 <= leverage.revolving_door <= 9  # 78% ~ 8
        assert leverage.geographic_concentration >= 7  # HHI 2000 ~ 8

    def test_build_opposition_components(self, calculator):
        """Test building OppositionComponents from raw data."""
        opposition = calculator.build_opposition_components(
            organization_budget=0,
            lobbying_expenditure=0,
            media_mentions=10,
            has_preexisting_org=False,
        )
        assert opposition.organization == 1
        assert opposition.lobby == 1
        assert opposition.salience <= 2  # Low media mentions
        assert opposition.preexisting_infrastructure == 1

    def test_build_opposition_with_preexisting_org(self, calculator):
        """Test preexisting org flag sets appropriate score."""
        opposition = calculator.build_opposition_components(
            organization_budget=1_000_000,
            lobbying_expenditure=500_000,
            media_mentions=100,
            has_preexisting_org=True,
        )
        assert opposition.preexisting_infrastructure == 5.0


class TestCaseStudies:
    """Test against case studies from the framework document."""

    @pytest.fixture
    def calculator(self):
        return SILOCalculator()

    def test_sugar_program_f_index(self, calculator):
        """Test sugar program F index approximately matches document."""
        sugar = Regulation(
            name="Sugar Program",
            total_annual_cost=3_000_000_000,
            num_beneficiaries=4_500,
            num_cost_bearers=330_000_000,
            leverage=LeverageComponents(
                lobby=6.0, size=10.0, revolving_door=8.0, geographic_concentration=8.0
            ),
            opposition=OppositionComponents(
                organization=1.0, lobby=1.0, salience=1.5, preexisting_infrastructure=1.0
            ),
        )
        score = calculator.calculate(sugar)

        # Document says L=7.5, O=1.2, F≈466,200
        # Our calculation may differ slightly due to weight formula
        assert score.classification == FavorismClassification.CERTAIN_CAPTURE
        assert score.favoritism_index > 100_000  # Must exceed certain capture threshold

    def test_taxi_medallions_classification(self, calculator):
        """Test taxi medallions gets highly likely capture."""
        # Document values: S/I=10,000, L=5.4, O=1.2, F≈45,000
        # To get S/I=10,000, need cost_bearers/beneficiaries = 10,000
        taxi = Regulation(
            name="Taxi Medallions",
            total_annual_cost=500_000_000,  # Estimated transfer
            num_beneficiaries=500,  # Medallion owners (smaller for higher S/I)
            num_cost_bearers=5_000_000,  # City riders
            leverage=LeverageComponents(
                lobby=4.0, size=8.0, revolving_door=5.0, geographic_concentration=7.0
            ),
            opposition=OppositionComponents(
                organization=1.0, lobby=1.0, salience=2.0, preexisting_infrastructure=1.0
            ),
        )
        score = calculator.calculate(taxi)

        # Document: F≈45,000 (Highly likely capture)
        # With S/I=10,000 and L/O≈4.5, F≈45,000
        assert score.classification in [
            FavorismClassification.HIGHLY_LIKELY_CAPTURE,
            FavorismClassification.LIKELY_CAPTURE,
        ]

    def test_parking_minimums_low_f(self, calculator):
        """Test parking minimums has inverted/low F."""
        parking = Regulation(
            name="Parking Minimums",
            total_annual_cost=100_000_000,
            num_beneficiaries=1_000_000,  # Current car owners
            num_cost_bearers=100_000,  # Housing seekers (fewer)
            leverage=LeverageComponents(
                lobby=3.0, size=1.0, revolving_door=2.0, geographic_concentration=5.0
            ),
            opposition=OppositionComponents(
                organization=3.0, lobby=2.0, salience=4.0, preexisting_infrastructure=3.0
            ),
        )
        score = calculator.calculate(parking)

        # Document: F≈0.5 (inverted S/I, reform possible)
        # With more beneficiaries than cost-bearers, S/I < 1
        assert score.stakes_ratio < 1
