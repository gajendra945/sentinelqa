from tests.conftest import token


def test_prompt_edit_creates_new_version(client):
    auth = token(client, "admin@one.test")
    headers = {"Authorization": f"Bearer {auth}"}
    first = client.post("/api/v1/prompts", headers=headers, json={"name": "Quality", "content": "Version one"})
    second = client.post("/api/v1/prompts", headers=headers, json={"name": "Quality", "content": "Version two"})
    assert first.json()["version"] == 1
    assert second.json()["version"] == 2
    prompts = client.get("/api/v1/prompts", headers=headers).json()
    assert len(prompts) == 2
