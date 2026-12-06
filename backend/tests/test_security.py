from tests.conftest import token


def test_organization_isolation(client):
    one = token(client, "admin@one.test")
    two = token(client, "admin@two.test")
    created = client.post("/api/v1/conversations", headers={"Authorization": f"Bearer {one}"}, json={"external_id": "private-1", "channel": "chat", "subject": "Private", "messages": [{"speaker": "customer", "content": "Secret"}]}).json()
    response = client.get(f"/api/v1/conversations/{created['id']}", headers={"Authorization": f"Bearer {two}"})
    assert response.status_code == 404

