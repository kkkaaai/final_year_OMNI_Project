"""Agent turn with integrations wired — drives the tool-use loop."""

import pytest
from fastapi.testclient import TestClient

from app.agent import anthropic as anthropic_client
from app.agent.mcp import client as mcp_client
from app.agent.mcp.client import ToolDescriptor
from tests._agent_stubs import tool_then_text_stub


def _signup(client: TestClient, email: str = "loop@b.com") -> str:
    r = client.post("/auth/signup", json={"email": email, "password": "hunter2hunter2"})
    assert r.status_code == 201
    return r.json()["token"]


def test_tool_loop_executes_tool_then_returns_text(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fake_list_tools(server_url, api_key=None, transport="streamable_http"):
        return [ToolDescriptor(
            name="echo",
            description="echoes",
            input_schema={"type": "object", "properties": {"text": {"type": "string"}}},
        )]

    tool_called: list[tuple[str, dict]] = []

    async def fake_call_tool(server_url, tool_name, arguments, api_key=None, transport="streamable_http"):
        tool_called.append((tool_name, arguments))
        return f"echo: {arguments.get('text')}"

    monkeypatch.setattr(mcp_client, "list_tools", fake_list_tools)
    monkeypatch.setattr(mcp_client, "call_tool", fake_call_tool)

    # Claude: first call asks to use `echo_demo_echo` (slug + name), second returns final text.
    monkeypatch.setattr(
        anthropic_client, "complete",
        tool_then_text_stub(
            tool_name="echo_demo_echo",
            tool_input={"text": "hello"},
            final_text="tool said: echo: hello",
        ),
    )

    jwt = _signup(client)
    headers = {"Authorization": f"Bearer {jwt}"}

    # Connect the fake integration so build_for_user sees it.
    r = client.post(
        "/api/integrations",
        headers=headers,
        json={"name": "echo demo", "server_url": "http://e/mcp", "auth_type": "none"},
    )
    assert r.status_code == 201
    assert r.json()["slug"] == "echo_demo"

    # Mint a token and push a message through the inbound path, which runs a turn.
    minted = client.post("/api/tokens", headers=headers, json={"name": "t"}).json()
    post = client.post(
        "/api/inbound/message",
        headers={"Authorization": f"Bearer {minted['token']}"},
        json={"content": "please echo hello"},
    )
    assert post.status_code == 200, post.text

    # Tool got invoked with the raw name ("echo"), not the prefixed one.
    assert tool_called == [("echo", {"text": "hello"})]

    history = client.get("/messages", headers=headers).json()
    assert [m["role"] for m in history] == ["user", "assistant"]
    assert history[-1]["content"] == "tool said: echo: hello"
