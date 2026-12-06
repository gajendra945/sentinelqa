from app.database import SessionLocal
from app.models import Conversation, Evaluation, Organization, Role, User
from app.security import hash_password
from tests.conftest import token


def test_admin_cannot_submit_human_review(client):
    db = SessionLocal(); org = db.query(Organization).filter_by(name="One").one()
    conversation = Conversation(organization_id=org.id, external_id="review-1", channel="chat", subject="Review")
    db.add(conversation); db.flush()
    evaluation = Evaluation(organization_id=org.id, conversation_id=conversation.id, status="completed", overall_score=72)
    db.add(evaluation); db.commit(); evaluation_id = evaluation.id; db.close()
    auth = token(client, "admin@one.test")
    response = client.post(f"/api/v1/evaluations/{evaluation_id}/review", headers={"Authorization": f"Bearer {auth}"}, json={"decision": "approved", "feedback": "Checked"})
    assert response.status_code == 403


def test_review_preserves_original_ai_score(client):
    db = SessionLocal(); org = db.query(Organization).filter_by(name="One").one()
    reviewer = User(organization_id=org.id, email="reviewer@one.test", full_name="Reviewer", password_hash=hash_password("password"), role=Role.reviewer)
    conversation = Conversation(organization_id=org.id, external_id="review-2", channel="email", subject="Review")
    db.add_all([reviewer, conversation]); db.flush()
    evaluation = Evaluation(organization_id=org.id, conversation_id=conversation.id, status="completed", overall_score=72)
    db.add(evaluation); db.commit(); evaluation_id = evaluation.id; db.close()
    auth = token(client, "reviewer@one.test")
    response = client.post(f"/api/v1/evaluations/{evaluation_id}/review", headers={"Authorization": f"Bearer {auth}"}, json={"decision": "approved", "corrected_score": 84, "feedback": "Evidence supports correction"})
    assert response.status_code == 201
    assert response.json()["original_score"] == 72
    db = SessionLocal(); assert db.get(Evaluation, evaluation_id).overall_score == 72; db.close()
