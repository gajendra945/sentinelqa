from dataclasses import dataclass


@dataclass(frozen=True)
class CriterionScore:
    score: float
    weight: float
    mandatory: bool = False
    passed: bool = True


def weighted_score(scores: list[CriterionScore]) -> float:
    if not scores:
        return 0.0
    total_weight = sum(item.weight for item in scores)
    if total_weight <= 0:
        raise ValueError("Total criterion weight must be positive")
    calculated = sum(item.score * item.weight for item in scores) / total_weight
    if any(item.mandatory and not item.passed for item in scores):
        calculated = min(calculated, 59.0)
    return round(calculated, 2)

