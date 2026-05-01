import pytest
from fastapi.testclient import TestClient

from app.agent import anthropic as anthropic_client
from app.agent import whisper as whisper_client
from app.agent.whisper import WhisperError
from app.ws import hub as hub_module


@pytest.fixture
def collected_events(monkeypatch: pytest.MonkeyPatch) -> list[dict]:
    """Replace hub.broadcast with a collector so we can assert on what would
    have been pushed to connected websockets."""
    events: list[dict] = []

    async def fake_broadcast(user_id, payload):
        events.append(payload)

    monkeypatch.setattr(hub_module.hub, "broadcast", fake_broadcast)
    return events


def _signup(client: TestClient, email: str = "voice@b.com") -> str:
    r = client.post("/auth/signup", json={"email": email, "password": "hunter2hunter2"})
    assert r.status_code == 201
    return r.json()["token"]


def test_voice_begin_broadcasts_listening(client: TestClient, collected_events: list[dict]) -> None:
    token = _signup(client)
    r = client.post("/voice/begin", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 204
    assert collected_events == [{"type": "listening", "state": "started"}]


def test_voice_upload_transcribes_and_runs_agent(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    collected_events: list[dict],
) -> None:
    async def fake_transcribe(audio, filename="clip.wav", mime="audio/wav"):
        assert audio == b"fake-wav-bytes"
        return "what's on my calendar"

    from app.agent.anthropic import AnthropicResponse

    async def fake_complete(system, messages, tools=None):
        return AnthropicResponse(stop_reason="end_turn", text="no calendar tool yet — check your phone.")

    monkeypatch.setattr(whisper_client, "transcribe", fake_transcribe)
    monkeypatch.setattr(anthropic_client, "complete", fake_complete)

    token = _signup(client)
    r = client.post(
        "/voice",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("clip.wav", b"fake-wav-bytes", "audio/wav")},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["transcript"] == "what's on my calendar"
    assert body["user_message_id"]
    assert body["assistant_message_id"]

    # Broadcast ordering: listening_stopped → user bubble → assistant bubble.
    assert collected_events[0] == {"type": "listening", "state": "stopped"}
    assert collected_events[1]["type"] == "message"
    assert collected_events[1]["role"] == "user"
    assert collected_events[1]["content"] == "what's on my calendar"
    assert collected_events[2]["type"] == "message"
    assert collected_events[2]["role"] == "assistant"
    assert collected_events[2]["content"] == "no calendar tool yet — check your phone."

    # Messages end up in the thread history.
    history = client.get("/messages", headers={"Authorization": f"Bearer {token}"}).json()
    assert [m["role"] for m in history] == ["user", "assistant"]


def test_voice_upload_whisper_failure_emits_listening_stopped(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    collected_events: list[dict],
) -> None:
    async def boom(audio, filename="clip.wav", mime="audio/wav"):
        raise WhisperError("upstream died")

    monkeypatch.setattr(whisper_client, "transcribe", boom)

    token = _signup(client, email="boom@b.com")
    r = client.post(
        "/voice",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("clip.wav", b"x", "audio/wav")},
    )
    assert r.status_code == 502
    # Phone doesn't get stuck with the pill on.
    assert collected_events == [{"type": "listening", "state": "stopped"}]
