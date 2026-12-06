from unittest.mock import patch
from app.database import SessionLocal
from app.models import Conversation, Organization
from tests.conftest import token


def test_duplicate_active_evaluation_is_prevented(client):
    db = SessionLocal(); org = db.query(Organization).filter_by(name="One").one()
    conversation = Conversation(organization_id=org.id, external_id="queue-1", channel="chat", subject="Queue")
    db.add(conversation); db.commit(); conversation_id = conversation.id; db.close()
    headers = {"Authorization": f"Bearer {token(client, 'admin@one.test')}"}
    with patch("app.worker.run_evaluation.delay") as delay:
        first = client.post(f"/api/v1/conversations/{conversation_id}/evaluations", headers=headers, json={"model_id": "mock-baseline-v1"})
        second = client.post(f"/api/v1/conversations/{conversation_id}/evaluations", headers=headers, json={"model_id": "mock-baseline-v1"})
    assert first.status_code == 202
    assert first.json()["id"] == second.json()["id"]
    delay.assert_called_once()


def test_criteria_versions_are_immutable_sets(client):
    headers = {"Authorization": f"Bearer {token(client, 'admin@one.test')}"}
    payload = {"criteria": [{"name": "Accuracy", "weight": 60}, {"name": "Compliance", "weight": 40, "mandatory": True}]}
    first = client.post("/api/v1/criteria", headers=headers, json=payload)
    second = client.post("/api/v1/criteria", headers=headers, json=payload)
    assert first.status_code == 201 and first.json()["version"] == 1
    assert second.status_code == 201 and second.json()["version"] == 2
    rows = client.get("/api/v1/criteria", headers=headers).json()
    assert {row["version"] for row in rows} == {1, 2}
