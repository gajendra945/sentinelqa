import pytest
from app.scoring import CriterionScore, weighted_score


def test_weighted_score_is_deterministic():
    assert weighted_score([CriterionScore(80, 30), CriterionScore(100, 70)]) == 94


def test_mandatory_failure_caps_score():
    assert weighted_score([CriterionScore(100, 1, mandatory=True, passed=False)]) == 59


def test_zero_weight_is_invalid():
    with pytest.raises(ValueError):
        weighted_score([CriterionScore(100, 0)])

