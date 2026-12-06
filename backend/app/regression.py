from statistics import mean
from app.models import ReferenceCase


THRESHOLDS = {"accuracy": 0.85, "precision": 0.85, "recall": 0.9, "max_score_deviation": 8.0}


def simulate(case: ReferenceCase, model_id: str) -> tuple[bool, float, int, int, float]:
    violation = case.expected_violation
    score = case.expected_score
    if model_id == "mock-cheap-v1" and case.expected_violation and case.category in {"policy_violation", "contradiction"}:
        violation = False
        score = min(score + 35, 94)
    elif model_id == "mock-cheap-v1":
        score = min(score + 3, 100)
    latency = 170 if model_id == "mock-cheap-v1" else 420
    tokens = 420
    cost = 0.0004 if model_id == "mock-cheap-v1" else 0.0022
    return violation, score, latency, tokens, cost


def calculate(cases: list[ReferenceCase], model_id: str, thresholds: dict | None = None) -> dict:
    gate = {**THRESHOLDS, **(thresholds or {})}
    tp = tn = fp = fn = 0
    deviations, results, latencies, costs = [], [], [], []
    for case in cases:
        predicted, score, latency, tokens, cost = simulate(case, model_id)
        if predicted and case.expected_violation: tp += 1
        elif predicted and not case.expected_violation: fp += 1
        elif not predicted and case.expected_violation: fn += 1
        else: tn += 1
        deviations.append(abs(score - case.expected_score)); latencies.append(latency); costs.append(cost)
        results.append({"case_id": case.id, "name": case.name, "expected_violation": case.expected_violation, "predicted_violation": predicted, "expected_score": case.expected_score, "predicted_score": score, "latency_ms": latency, "tokens": tokens, "cost": cost, "passed": predicted == case.expected_violation and abs(score - case.expected_score) <= gate["max_score_deviation"]})
    total = len(cases) or 1
    metrics = {"accuracy": round((tp + tn) / total, 4), "precision": round(tp / (tp + fp), 4) if tp + fp else 1.0, "recall": round(tp / (tp + fn), 4) if tp + fn else 1.0, "f1": round(2 * tp / (2 * tp + fp + fn), 4) if 2 * tp + fp + fn else 1.0, "mean_score_deviation": round(mean(deviations), 2) if deviations else 0, "average_latency_ms": round(mean(latencies), 1) if latencies else 0, "estimated_cost": round(sum(costs), 6), "cases": len(cases)}
    allowed = metrics["accuracy"] >= gate["accuracy"] and metrics["precision"] >= gate["precision"] and metrics["recall"] >= gate["recall"] and metrics["mean_score_deviation"] <= gate["max_score_deviation"]
    return {"metrics": metrics, "thresholds": gate, "promotion_allowed": allowed, "results": results}
