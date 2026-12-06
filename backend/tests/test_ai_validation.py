import pytest
from pydantic import ValidationError
from app.evaluation import StructuredEvaluationOutput


def test_invalid_ai_score_is_rejected():
    with pytest.raises(ValidationError):
        StructuredEvaluationOutput.model_validate({"criteria": [{"criterion_id": "1", "criterion": "Compliance", "score": 120, "passed": True, "explanation": "invalid score", "evidence_status": "verified", "excerpts": [], "citations": []}], "evidence_sufficient": True, "provider": "test", "injection_defense": "enabled"})


def test_unknown_evidence_status_is_rejected():
    with pytest.raises(ValidationError):
        StructuredEvaluationOutput.model_validate({"criteria": [{"criterion_id": "1", "criterion": "Compliance", "score": 80, "passed": True, "explanation": "bad enum", "evidence_status": "probably_ok", "excerpts": [], "citations": []}], "evidence_sufficient": True, "provider": "test", "injection_defense": "enabled"})
