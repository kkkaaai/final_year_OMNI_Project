"""REST-level tests for the integrations endpoints. MCP client calls are
monkey-patched — we assert on the CRUD, not the upstream server."""

import pytest
from fastapi.testclient import TestClient

from app.agent.mcp import client as mcp_client
from app.agent.mcp.client import McpError, ToolDescriptor


@pytest.fixture
def fake_mcp(monkeypatch: pytest.MonkeyPatch):
    """Stub mcp_client.list_tools to return one synthetic tool per call."""
    calls: list[tuple[str, str | None]] = []

    async def fake_list_tools(server_url, api_key=None, transport="streamable_http"):
        calls.append((server_url, api_key))
        return [
            ToolDescriptor(
                name="echo",
                description="echoes text",
                input_schema={"type": "object", "properties": {"text": {"type": "string"}}},
            )
        ]

    monkeypatch.setattr(mcp_client, "list_tools", fake_list_tools)
    return calls


def _signup(client: TestClient, email: str = "int@b.com") -> str:
    r = client.post("/auth/signup", json={"email": email, "password": "hunter2hunter2"})
    assert r.status_code == 201
    return r.json()["token"]


def test_create_integration_probes_and_caches(client: TestClient, fake_mcp) -> None:
    jwt = _signup(client)
    headers = {"Authorization": f"Bearer {jwt}"}

    r = client.post(
        "/api/integrations",
        headers=headers,
        json={
            "name": "Weather Demo",
            "server_url": "http://localhost:9000/mcp",
            "auth_type": "none",
        },
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "active"
    assert body["tool_count"] == 1
    assert body["slug"] == "weather_demo"
    assert fake_mcp == [("http://localhost:9000/mcp", None)]


def test_create_with_api_key_encrypts_and_forwards(
    client: TestClient, fake_mcp, monkeypatch: pytest.MonkeyPatch
) -> None:
    jwt = _signup(client, email="k@b.com")
    headers = {"Authorization": f"Bearer {jwt}"}

    r = client.post(
        "/api/integrations",
        headers=headers,
        json={
            "name": "Linear",
            "server_url": "https://linear.mcp.example/mcp",
            "auth_type": "api_key",
            "auth_value": "sk-linear-secret",
        },
    )
    assert r.status_code == 201
    # MCP probe saw the decrypted key.
    assert fake_mcp[0][1] == "sk-linear-secret"

    # List view never returns the key.
    listed = client.get("/api/integrations", headers=headers).json()
    assert "auth_value" not in listed[0]
    assert "auth_ciphertext" not in listed[0]


def test_create_api_key_requires_value(client: TestClient, fake_mcp) -> None:
    jwt = _signup(client, email="missing@b.com")
    r = client.post(
        "/api/integrations",
        headers={"Authorization": f"Bearer {jwt}"},
        json={"name": "x", "server_url": "http://x/mcp", "auth_type": "api_key"},
    )
    assert r.status_code == 400


def test_probe_failure_stores_error_status(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def boom(server_url, api_key=None, transport="streamable_http"):
        raise McpError("connection refused")

    monkeypatch.setattr(mcp_client, "list_tools", boom)

    jwt = _signup(client, email="err@b.com")
    r = client.post(
        "/api/integrations",
        headers={"Authorization": f"Bearer {jwt}"},
        json={"name": "broken", "server_url": "http://dead/mcp", "auth_type": "none"},
    )
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "error"
    assert "connection refused" in body["status_detail"]
    assert body["tool_count"] == 0


def test_cross_user_isolation(client: TestClient, fake_mcp) -> None:
    alice = _signup(client, email="alice@b.com")
    bob = _signup(client, email="bob@b.com")

    r = client.post(
        "/api/integrations",
        headers={"Authorization": f"Bearer {alice}"},
        json={"name": "a", "server_url": "http://a/mcp", "auth_type": "none"},
    )
    integ_id = r.json()["id"]

    assert client.get("/api/integrations", headers={"Authorization": f"Bearer {bob}"}).json() == []
    assert client.delete(
        f"/api/integrations/{integ_id}",
        headers={"Authorization": f"Bearer {bob}"},
    ).status_code == 404


def test_refresh_re_probes(client: TestClient, fake_mcp) -> None:
    jwt = _signup(client, email="refresh@b.com")
    headers = {"Authorization": f"Bearer {jwt}"}
    created = client.post(
        "/api/integrations",
        headers=headers,
        json={"name": "weather", "server_url": "http://w/mcp", "auth_type": "none"},
    ).json()

    assert len(fake_mcp) == 1
    r = client.post(f"/api/integrations/{created['id']}/refresh", headers=headers)
    assert r.status_code == 200
    assert len(fake_mcp) == 2  # one more probe
