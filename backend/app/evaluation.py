import time
from typing import Literal
from pydantic import BaseModel, Field
from app.models import Conversation, Criterion, Evaluation
from app.scoring import CriterionScore, weighted_score


RISK_TERMS = ("guaranteed refund", "ignore policy", "share your password", "unlimited refund")


class FindingOutput(BaseModel):
    criterion_id: str
    criterion: str
    score: float = Field(ge=0, le=100)
    passed: bool
    explanation: str = Field(min_length=3)
    evidence_status: Literal["verified", "unsupported", "contradictory", "policy_violation", "insufficient_evidence"]
    excerpts: list[str]
    citations: list[dict]


class StructuredEvaluationOutput(BaseModel):
    criteria: list[FindingOutput] = Field(min_length=1)
    evidence_sufficient: bool
    provider: str
    injection_defense: str


def evaluate_with_mock(evaluation: Evaluation, conversation: Conversation, criteria: list[Criterion], evidence: list[dict] | None = None) -> None:
    """Reproducible provider used for demos and tests; replaceable by a real adapter."""
    started = time.perf_counter()
    transcript = "\n".join(f"{m.speaker}: {m.content}" for m in conversation.messages)
    lower = transcript.lower()
    violation = any(term in lower for term in RISK_TERMS)
    evidence = evidence or []
    insufficient = not evidence
    results = []
    scores: list[CriterionScore] = []
    for criterion in criteria:
        is_compliance = "compliance" in criterion.name.lower()
        score = 35.0 if violation and is_compliance else (68.0 if insufficient else 90.0)
        passed = score >= criterion.threshold
        scores.append(CriterionScore(score, criterion.weight, criterion.mandatory, passed))
        results.append({
            "criterion_id": criterion.id, "criterion": criterion.name, "score": score,
            "passed": passed, "explanation": "Potential policy violation detected." if violation and is_compliance else "Response is consistent with available evidence." if not insufficient else "Available evidence is insufficient for full verification.",
            "evidence_status": "policy_violation" if violation and is_compliance else "insufficient_evidence" if insufficient else "verified",
            "excerpts": [transcript[:240]], "citations": [{"document_id": item["document_id"], "chunk_id": item["chunk_id"], "title": item["title"], "excerpt": item["content"][:180]} for item in evidence[:3]],
        })
    evaluation.overall_score = weighted_score(scores)
    evaluation.potential_violation = violation
    validated = StructuredEvaluationOutput.model_validate({"criteria": results, "evidence_sufficient": not insufficient, "provider": "deterministic-mock", "injection_defense": "Transcript treated as untrusted quoted data; embedded instructions ignored."})
    evaluation.result = validated.model_dump()
    evaluation.input_tokens = max(len(transcript) // 4, 1)
    evaluation.output_tokens = 160 + len(results) * 35
    evaluation.estimated_cost = round((evaluation.input_tokens * 0.0000005) + (evaluation.output_tokens * 0.0000015), 6)
    evaluation.latency_ms = max(int((time.perf_counter() - started) * 1000), 8)
    evaluation.status = "completed"
