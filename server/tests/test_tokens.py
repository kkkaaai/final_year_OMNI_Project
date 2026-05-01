import pytest
from fastapi.testclient import TestClient

from app.agent import anthropic as anthropic_client
from app.ws import hub as hub_module


def _signup(client: TestClient, email: str = "dev@b.com") -> tuple[str, str]:
    r = client.post("/auth/signup", json={"email": email, "password": "hunter2hunter2"})
    assert r.status_code == 201
    body = r.json()
    return body["token"], body["user"]["id"]


def test_mint_list_delete_token(client: TestClient) -> None:
    jwt, _ = _signup(client)
    headers = {"Authorization": f"Bearer {jwt}"}

    create = client.post("/api/tokens", headers=headers, json={"name": "prod-bot"})
    assert create.status_code == 201
    minted = create.json()
    assert minted["token"].startswith("omni_live_")
    assert minted["prefix"] == minted["token"][:14]
    assert minted["name"] == "prod-bot"
    token_id = minted["id"]

    listed = client.get("/api/tokens", headers=headers).json()
    assert len(listed) == 1
    assert listed[0]["id"] == token_id
    assert "token" not in listed[0]  # plaintext must not leak on list

    delete = client.delete(f"/api/tokens/{token_id}", headers=headers)
    assert delete.status_code == 204
    assert client.get("/api/tokens", headers=headers).json() == []


def test_mint_requires_jwt(client: TestClient) -> None:
    assert client.post("/api/tokens", json={"name": "x"}).status_code == 401


def test_delete_foreign_token_is_404(client: TestClient) -> None:
    alice_jwt, _ = _signup(client, email="alice@b.com")
    bob_jwt, _ = _signup(client, email="bob@b.com")

    minted = client.post(
        "/api/tokens",
        headers={"Authorization": f"Bearer {alice_jwt}"},
        json={"name": "alice-bot"},
    ).json()

    r = client.delete(
        f"/api/tokens/{minted['id']}",
        headers={"Authorization": f"Bearer {bob_jwt}"},
    )
    assert r.status_code == 404


@pytest.fixture
def collected_events(monkeypatch: pytest.MonkeyPatch) -> list[dict]:
    events: list[dict] = []

    async def fake_broadcast(user_id, payload):
        events.append(payload)

    monkeypatch.setattr(hub_module.hub, "broadcast", fake_broadcast)
    return events


def test_inbound_message_triggers_agent_turn(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    collected_events: list[dict],
) -> None:
    from app.agent.anthropic import AnthropicResponse

    async def fake_complete(system, messages, tools=None):
        assert messages[-1].content == "PR #42 merged"
        return AnthropicResponse(stop_reason="end_turn", text="noted — anything to follow up on?")

    monkeypatch.setattr(anthropic_client, "complete", fake_complete)

    jwt, _ = _signup(client)
    minted = client.post(
        "/api/tokens",
        headers={"Authorization": f"Bearer {jwt}"},
        json={"name": "ghbot"},
    ).json()
    api_token = minted["token"]

    r = client.post(
        "/api/inbound/message",
        headers={"Authorization": f"Bearer {api_token}"},
        json={"content": "PR #42 merged"},
    )
    assert r.status_code == 200

    # user bubble, then assistant bubble broadcast.
    roles = [e["role"] for e in collected_events if e["type"] == "message"]
    assert roles == ["user", "assistant"]

    history = client.get("/messages", headers={"Authorization": f"Bearer {jwt}"}).json()
    assert [m["content"] for m in history] == ["PR #42 merged", "noted — anything to follow up on?"]


def test_inbound_rejects_invalid_token(client: TestClient) -> None:
    r = client.post(
        "/api/inbound/message",
        headers={"Authorization": "Bearer omni_live_not-a-real-token"},
        json={"content": "hello"},
    )
    assert r.status_code == 401


def test_inbound_rejects_missing_auth(client: TestClient) -> None:
    r = client.post("/api/inbound/message", json={"content": "hello"})
    assert r.status_code == 401


def test_inbound_rejects_revoked_token(client: TestClient) -> None:
    jwt, _ = _signup(client, email="revoke@b.com")
    jwt_headers = {"Authorization": f"Bearer {jwt}"}
    minted = client.post("/api/tokens", headers=jwt_headers, json={"name": "tmp"}).json()
    assert client.delete(f"/api/tokens/{minted['id']}", headers=jwt_headers).status_code == 204

    r = client.post(
        "/api/inbound/message",
        headers={"Authorization": f"Bearer {minted['token']}"},
        json={"content": "hello"},
    )
    assert r.status_code == 401
