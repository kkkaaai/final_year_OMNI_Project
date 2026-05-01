import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.agent import anthropic as anthropic_client
from app.agent.anthropic import AnthropicError
from app.agent.turn import FALLBACK_REPLY
from tests._agent_stubs import plain_text_stub


def _signup(client: TestClient, email: str = "ws@b.com") -> str:
    r = client.post("/auth/signup", json={"email": email, "password": "hunter2hunter2"})
    assert r.status_code == 201
    return r.json()["token"]


def test_ws_rejects_missing_token(client: TestClient) -> None:
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws/chat") as ws:
            ws.receive_json()


def test_ws_roundtrip_runs_agent_turn(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict = {}
    monkeypatch.setattr(
        anthropic_client, "complete",
        plain_text_stub("hi kai, that's a stub reply.", capture=captured),
    )

    token = _signup(client)
    with client.websocket_connect(f"/ws/chat?token={token}") as ws:
        assert ws.receive_json() == {"type": "ready"}
        ws.send_json({"type": "message", "content": "hello"})
        user_event = ws.receive_json()
        assistant_event = ws.receive_json()

    assert user_event["role"] == "user"
    assert user_event["content"] == "hello"
    assert assistant_event["role"] == "assistant"
    assert assistant_event["content"] == "hi kai, that's a stub reply."

    assert captured["messages"][-1].role == "user"
    assert captured["messages"][-1].content == "hello"
    assert "omni" in captured["system"].lower()
    assert captured["tools"] is None

    history = client.get("/messages", headers={"Authorization": f"Bearer {token}"}).json()
    assert [m["role"] for m in history] == ["user", "assistant"]


def test_ws_falls_back_when_anthropic_fails(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def boom(system, messages, tools=None):
        raise AnthropicError("upstream exploded")

    monkeypatch.setattr(anthropic_client, "complete", boom)

    token = _signup(client, email="fallback@b.com")
    with client.websocket_connect(f"/ws/chat?token={token}") as ws:
        assert ws.receive_json() == {"type": "ready"}
        ws.send_json({"type": "message", "content": "are you there"})
        ws.receive_json()
        assistant_event = ws.receive_json()

    assert assistant_event["role"] == "assistant"
    assert assistant_event["content"] == FALLBACK_REPLY
