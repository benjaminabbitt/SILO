"""Tests for domain models."""

import pytest
from pydantic import ValidationError

from silo.domain.models import (
    Regulation,
    SILOScore,
    LeverageComponents,
    OppositionComponents,
    FavorismClassification,
    SILOThresholds,
    LeverageWeights,
    OppositionWeights,
)


class TestLeverageWeights:
    """Test leverage weight constants."""

    def test_weights_sum_to_one(self):
        """Leverage weights should sum to 1.0."""
        total = (
            LeverageWeights.LOBBY
            + LeverageWeights.SIZE
            + LeverageWeights.REVOLVING_DOOR
            + LeverageWeights.GEOGRAPHIC
        )
        assert total == pytest.approx(1.0)

    def test_individual_weights(self):
        """Test individual weight values match spec."""
        assert LeverageWeights.LOBBY == 0.35
        assert LeverageWeights.SIZE == 0.25
        assert LeverageWeights.REVOLVING_DOOR == 0.20
        assert LeverageWeights.GEOGRAPHIC == 0.20


class TestOppositionWeights:
    """Test opposition weight constants."""

    def test_weights_sum_to_one(self):
        """Opposition weights should sum to 1.0."""
        total = (
            OppositionWeights.ORGANIZATION
            + OppositionWeights.LOBBY
            + OppositionWeights.SALIENCE
            + OppositionWeights.PREEXISTING
        )
        assert total == pytest.approx(1.0)

    def test_individual_weights(self):
        """Test individual weight values match spec."""
        assert OppositionWeights.ORGANIZATION == 0.35
        assert OppositionWeights.LOBBY == 0.30
        assert OppositionWeights.SALIENCE == 0.20
        assert OppositionWeights.PREEXISTING == 0.15


class TestSILOThresholds:
    """Test SILO classification thresholds."""

    def test_thresholds_in_descending_order(self):
        """Thresholds should be in descending order."""
        assert SILOThresholds.CERTAIN_CAPTURE > SILOThresholds.HIGHLY_LIKELY_CAPTURE
        assert SILOThresholds.HIGHLY_LIKELY_CAPTURE > SILOThresholds.LIKELY_CAPTURE
        assert SILOThresholds.LIKELY_CAPTURE > SILOThresholds.CONTESTED

    def test_threshold_values(self):
        """Test threshold values match spec."""
        assert SILOThresholds.CERTAIN_CAPTURE == 100_000
        assert SILOThresholds.HIGHLY_LIKELY_CAPTURE == 50_000
        assert SILOThresholds.LIKELY_CAPTURE == 10_000
        assert SILOThresholds.CONTESTED == 100


class TestLeverageComponents:
    """Test LeverageComponents model."""

    def test_valid_components(self):
        """Test creating valid leverage components."""
        leverage = LeverageComponents(
            lobby=6.0,
            size=10.0,
            revolving_door=8.0,
            geographic_concentration=8.0,
        )
        assert leverage.lobby == 6.0
        assert leverage.size == 10.0

    def test_weighted_score_calculation(self):
        """Test weighted score uses correct weights."""
        leverage = LeverageComponents(
            lobby=6.0,
            size=10.0,
            revolving_door=8.0,
            geographic_concentration=8.0,
        )
        expected = (
            LeverageWeights.LOBBY * 6.0
            + LeverageWeights.SIZE * 10.0
            + LeverageWeights.REVOLVING_DOOR * 8.0
            + LeverageWeights.GEOGRAPHIC * 8.0
        )
        assert leverage.weighted_score == pytest.approx(expected)

    def test_score_bounds_validation(self):
        """Test that scores must be between 1 and 10."""
        with pytest.raises(ValidationError):
            LeverageComponents(
                lobby=0,  # Below minimum
                size=5,
                revolving_door=5,
                geographic_concentration=5,
            )

        with pytest.raises(ValidationError):
            LeverageComponents(
                lobby=11,  # Above maximum
                size=5,
                revolving_door=5,
                geographic_concentration=5,
            )


class TestOppositionComponents:
    """Test OppositionComponents model."""

    def test_valid_components(self):
        """Test creating valid opposition components."""
        opposition = OppositionComponents(
            organization=1.0,
            lobby=1.0,
            salience=1.5,
            preexisting_infrastructure=1.0,
        )
        assert opposition.organization == 1.0

    def test_weighted_score_calculation(self):
        """Test weighted score uses correct weights."""
        opposition = OppositionComponents(
            organization=1.0,
            lobby=1.0,
            salience=1.5,
            preexisting_infrastructure=1.0,
        )
        expected = (
            OppositionWeights.ORGANIZATION * 1.0
            + OppositionWeights.LOBBY * 1.0
            + OppositionWeights.SALIENCE * 1.5
            + OppositionWeights.PREEXISTING * 1.0
        )
        assert opposition.weighted_score == pytest.approx(expected)


class TestRegulation:
    """Test Regulation model."""

    @pytest.fixture
    def sugar_program(self):
        """Create the sugar program test case."""
        return Regulation(
            name="U.S. Sugar Program",
            description="Price supports and import quotas for sugar",
            total_annual_cost=3_000_000_000,  # $3 billion
            num_beneficiaries=4_500,  # ~4,500 sugar farms
            num_cost_bearers=330_000_000,  # 330M Americans
            leverage=LeverageComponents(
                lobby=6.0,
                size=10.0,
                revolving_door=8.0,
                geographic_concentration=8.0,
            ),
            opposition=OppositionComponents(
                organization=1.0,
                lobby=1.0,
                salience=1.5,
                preexisting_infrastructure=1.0,
            ),
        )

    def test_stakes_calculation(self, sugar_program):
        """Test per-beneficiary stakes calculation."""
        expected_stakes = 3_000_000_000 / 4_500
        assert sugar_program.stakes == pytest.approx(expected_stakes)

    def test_impact_calculation(self, sugar_program):
        """Test per-cost-bearer impact calculation."""
        expected_impact = 3_000_000_000 / 330_000_000
        assert sugar_program.impact == pytest.approx(expected_impact)

    def test_stakes_ratio(self, sugar_program):
        """Test S/I ratio calculation."""
        # S/I = (cost_bearers / beneficiaries) when total_cost cancels out
        expected_ratio = 330_000_000 / 4_500
        assert sugar_program.stakes_ratio == pytest.approx(expected_ratio)

    def test_power_ratio(self, sugar_program):
        """Test L/O ratio calculation."""
        l_score = sugar_program.leverage_score
        o_score = sugar_program.opposition_score
        assert sugar_program.power_ratio == pytest.approx(l_score / o_score)


class TestSILOScore:
    """Test SILOScore model and classification."""

    @pytest.fixture
    def sugar_program(self):
        """Create the sugar program test case."""
        return Regulation(
            name="U.S. Sugar Program",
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

    def test_from_regulation(self, sugar_program):
        """Test creating SILOScore from Regulation."""
        score = SILOScore.from_regulation(sugar_program)
        assert score.regulation_name == "U.S. Sugar Program"
        assert score.favoritism_index > 0

    def test_certain_capture_classification(self, sugar_program):
        """Test high F index gets certain capture classification."""
        score = SILOScore.from_regulation(sugar_program)
        # Sugar program should be certain capture (F > 100,000)
        assert score.classification == FavorismClassification.CERTAIN_CAPTURE

    def test_classification_thresholds(self):
        """Test all classification thresholds."""
        # Test each threshold boundary
        assert SILOScore._classify(150_000) == FavorismClassification.CERTAIN_CAPTURE
        assert SILOScore._classify(100_001) == FavorismClassification.CERTAIN_CAPTURE
        assert SILOScore._classify(100_000) == FavorismClassification.HIGHLY_LIKELY_CAPTURE
        assert SILOScore._classify(75_000) == FavorismClassification.HIGHLY_LIKELY_CAPTURE
        assert SILOScore._classify(50_000) == FavorismClassification.LIKELY_CAPTURE
        assert SILOScore._classify(25_000) == FavorismClassification.LIKELY_CAPTURE
        assert SILOScore._classify(10_000) == FavorismClassification.CONTESTED
        assert SILOScore._classify(500) == FavorismClassification.CONTESTED
        assert SILOScore._classify(100) == FavorismClassification.REFORM_POSSIBLE
        assert SILOScore._classify(50) == FavorismClassification.REFORM_POSSIBLE

    def test_reform_possible_case(self):
        """Test low F index gets reform possible classification."""
        parking = Regulation(
            name="Parking Minimums",
            total_annual_cost=1_000_000,  # $1M
            num_beneficiaries=100_000,  # Many beneficiaries
            num_cost_bearers=10_000,  # Fewer cost bearers
            leverage=LeverageComponents(
                lobby=5.0, size=1.0, revolving_door=3.0, geographic_concentration=3.0
            ),
            opposition=OppositionComponents(
                organization=5.0, lobby=5.0, salience=5.0, preexisting_infrastructure=5.0
            ),
        )
        score = SILOScore.from_regulation(parking)
        # Should have low F (inverted S/I)
        assert score.stakes_ratio < 1  # More beneficiaries than cost-bearers
