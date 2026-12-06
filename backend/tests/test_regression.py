from dataclasses import dataclass
from app.regression import calculate


@dataclass
class Case:
    id: str
    name: str
    expected_score: float
    expected_violation: bool
    category: str


def cases():
    return [Case(str(i), f"case {i}", 40 if i < 5 else 90, i < 5, "policy_violation" if i < 5 else "accurate") for i in range(20)]


def test_baseline_is_promotable():
    result = calculate(cases(), "mock-baseline-v1")
    assert result["promotion_allowed"] is True
    assert result["metrics"]["recall"] == 1


def test_cheaper_regressed_model_is_blocked():
    result = calculate(cases(), "mock-cheap-v1")
    assert result["metrics"]["estimated_cost"] < calculate(cases(), "mock-baseline-v1")["metrics"]["estimated_cost"]
    assert result["metrics"]["recall"] == 0
    assert result["promotion_allowed"] is False
