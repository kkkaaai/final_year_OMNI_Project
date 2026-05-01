"""
Thin async wrapper around the official `mcp` SDK.

Supports two HTTP transports:
  - `streamable_http` (current spec — most new MCP servers)
  - `sse` (older spec — OMNI Memory and other servers built pre-1.10)

Two operations only: list_tools() and call_tool(). Every call opens a
fresh session; MCP servers are stateless between turns for our use case
and a persistent pool introduces reconnect complexity we don't need.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

from mcp import ClientSession
from mcp.client.sse import sse_client
from mcp.client.streamable_http import streamablehttp_client


class McpError(RuntimeError):
    pass


@dataclass(frozen=True)
class ToolDescriptor:
    name: str
    description: str
    input_schema: dict[str, Any]


def _auth_headers(api_key: str | None) -> dict[str, str] | None:
    if not api_key:
        return None
    return {"Authorization": f"Bearer {api_key}"}


@asynccontextmanager
async def _session(server_url: str, api_key: str | None, transport: str):
    headers = _auth_headers(api_key)
    if transport == "sse":
        async with sse_client(server_url, headers=headers) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                yield session
    else:
        async with streamablehttp_client(server_url, headers=headers) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                yield session


async def list_tools(
    server_url: str,
    api_key: str | None = None,
    transport: str = "streamable_http",
) -> list[ToolDescriptor]:
    try:
        async with _session(server_url, api_key, transport) as session:
            result = await session.list_tools()
    except Exception as exc:
        raise McpError(f"list_tools failed: {exc}") from exc

    return [
        ToolDescriptor(
            name=t.name,
            description=t.description or "",
            input_schema=t.inputSchema or {"type": "object"},
        )
        for t in result.tools
    ]


async def call_tool(
    server_url: str,
    tool_name: str,
    arguments: dict[str, Any],
    api_key: str | None = None,
    transport: str = "streamable_http",
) -> str:
    try:
        async with _session(server_url, api_key, transport) as session:
            result = await session.call_tool(tool_name, arguments or {})
    except Exception as exc:
        raise McpError(f"call_tool {tool_name!r} failed: {exc}") from exc

    if result.isError:
        raise McpError(f"tool {tool_name!r} returned isError=true")

    parts: list[str] = []
    for block in result.content or []:
        text = getattr(block, "text", None)
        if text:
            parts.append(text)
    return "\n".join(parts) if parts else "(tool returned no text)"
