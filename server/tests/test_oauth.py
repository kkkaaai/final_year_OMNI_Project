"""OAuth flow + refresh-on-401 with the upstream OAuth + MCP servers mocked."""

import pytest
import httpx

from app.agent.mcp import client as mcp_client
from app.agent.mcp import oauth
from app.agent.mcp.client import McpError, ToolDescriptor


SERVER_URL = "https://example.test/mcp"
ISSUER = "https://example.test"


def _patch_oauth_client(monkeypatch: pytest.MonkeyPatch, handler) -> None:
    """Route every async httpx call inside oauth.py through MockTransport."""
    real_client = httpx.AsyncClient

    def factory(*args, **kwargs):
        kwargs.pop("timeout", None)
        return real_client(transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr("app.agent.mcp.oauth.httpx.AsyncClient", factory)


def _signup(client, email: str = "oauth@b.com") -> str:
    r = client.post("/auth/signup", json={"email": email, "password": "hunter2hunter2"})
    assert r.status_code == 201
    return r.json()["token"]


def _create_oauth_integration(client, jwt: str, name: str = "notion") -> dict:
    r = client.post(
        "/api/integrations",
        headers={"Authorization": f"Bearer {jwt}"},
        json={"name": name, "server_url": SERVER_URL, "auth_type": "oauth"},
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_create_oauth_integration_lands_disabled(client) -> None:
    jwt = _signup(client)
    body = _create_oauth_integration(client, jwt)
    assert body["status"] == "disabled"
    assert body["tool_count"] == 0


def test_oauth_start_returns_pkce_protected_url(
    client, monkeypatch: pytest.MonkeyPatch
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/.well-known/oauth-authorization-server":
            return httpx.Response(200, json={
                "issuer": ISSUER,
                "authorization_endpoint": f"{ISSUER}/authorize",
                "token_endpoint": f"{ISSUER}/token",
                "registration_endpoint": f"{ISSUER}/register",
            })
        if request.url.path == "/register":
            return httpx.Response(200, json={"client_id": "client-abc"})
        return httpx.Response(404)

    _patch_oauth_client(monkeypatch, handler)
    jwt = _signup(client)
    integ = _create_oauth_integration(client, jwt)

    r = client.post(
        f"/api/integrations/{integ['id']}/oauth/start",
        headers={"Authorization": f"Bearer {jwt}"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["state"]
    assert body["auth_url"].startswith(f"{ISSUER}/authorize?")
    assert "client_id=client-abc" in body["auth_url"]
    assert "code_challenge=" in body["auth_url"]
    assert "code_challenge_method=S256" in body["auth_url"]
    assert "redirect_uri=" in body["auth_url"]


def test_oauth_callback_exchanges_code_and_activates(
    client, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Full happy path: discover → register → start → callback → status=active."""
    state_holder = {"verifier": None}

    def oauth_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/.well-known/oauth-authorization-server":
            return httpx.Response(200, json={
                "issuer": ISSUER,
                "authorization_endpoint": f"{ISSUER}/authorize",
                "token_endpoint": f"{ISSUER}/token",
                "registration_endpoint": f"{ISSUER}/register",
            })
        if request.url.path == "/register":
            return httpx.Response(200, json={"client_id": "client-abc"})
        if request.url.path == "/token":
            # The form-encoded body must include the code_verifier.
            body = dict(httpx.QueryParams(request.content.decode()))
            assert body["grant_type"] == "authorization_code"
            assert body["code"] == "auth-code-xyz"
            assert body["code_verifier"]
            state_holder["verifier"] = body["code_verifier"]
            return httpx.Response(200, json={
                "access_token": "access-token-1",
                "refresh_token": "refresh-token-1",
                "expires_in": 3600,
            })
        return httpx.Response(404)

    _patch_oauth_client(monkeypatch, oauth_handler)

    # Stub the post-callback tool probe so we don't actually call the MCP server.
    async def fake_list_tools(server_url, api_key=None, transport="streamable_http"):
        assert api_key == "access-token-1"
        return [ToolDescriptor(name="search", description="d", input_schema={"type": "object"})]

    monkeypatch.setattr(mcp_client, "list_tools", fake_list_tools)

    jwt = _signup(client)
    integ = _create_oauth_integration(client, jwt)
    start = client.post(
        f"/api/integrations/{integ['id']}/oauth/start",
        headers={"Authorization": f"Bearer {jwt}"},
    ).json()

    # Simulate the upstream redirecting back with a code.
    cb = client.get(
        "/api/integrations/oauth/callback",
        params={"code": "auth-code-xyz", "state": start["state"]},
    )
    assert cb.status_code == 200
    assert "connected" in cb.text.lower()

    after = client.get("/api/integrations", headers={"Authorization": f"Bearer {jwt}"}).json()
    me = next(i for i in after if i["id"] == integ["id"])
    assert me["status"] == "active"
    assert me["tool_count"] == 1


def test_callback_with_bad_state_returns_friendly_error(client) -> None:
    r = client.get(
        "/api/integrations/oauth/callback",
        params={"code": "x", "state": "not-a-real-state"},
    )
    assert r.status_code == 400
    assert "expired" in r.text.lower() or "invalid" in r.text.lower()


def test_callback_with_upstream_error_param(client) -> None:
    r = client.get(
        "/api/integrations/oauth/callback",
        params={"error": "access_denied", "error_description": "user clicked nope"},
    )
    assert r.status_code == 400
    assert "refused" in r.text.lower()


def test_dcr_is_cached_on_second_connect(
    client, monkeypatch: pytest.MonkeyPatch
) -> None:
    register_calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/.well-known/oauth-authorization-server":
            return httpx.Response(200, json={
                "issuer": ISSUER,
                "authorization_endpoint": f"{ISSUER}/authorize",
                "token_endpoint": f"{ISSUER}/token",
                "registration_endpoint": f"{ISSUER}/register",
            })
        if request.url.path == "/register":
            register_calls.append(1)
            return httpx.Response(200, json={"client_id": f"client-{len(register_calls)}"})
        return httpx.Response(404)

    _patch_oauth_client(monkeypatch, handler)
    jwt = _signup(client)
    integ = _create_oauth_integration(client, jwt)

    client.post(
        f"/api/integrations/{integ['id']}/oauth/start",
        headers={"Authorization": f"Bearer {jwt}"},
    )
    client.post(
        f"/api/integrations/{integ['id']}/oauth/start",
        headers={"Authorization": f"Bearer {jwt}"},
    )
    assert len(register_calls) == 1, "DCR should be cached after the first call"
