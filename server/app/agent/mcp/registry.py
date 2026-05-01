"""
Per-user tool registry. Flattens every active integration's tools into a
single list for Claude, namespaced by integration slug so two servers can
both have a `search` tool without colliding.

Claude's tool names constrain to `[a-zA-Z0-9_-]{1,64}`; we enforce that on
the caller side by slug-sanitizing at integration creation time.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.mcp import client as mcp_client
from app.agent.mcp import oauth
from app.agent.mcp.client import McpError, ToolDescriptor
from app.auth.secrets import decrypt
from app.models import Integration, IntegrationAuthType, IntegrationStatus, OAuthClient

logger = logging.getLogger(__name__)

TOOLS_CACHE_TTL_S = 300  # 5 min; we refresh on cache miss or hit via the API


@dataclass
class ExposedTool:
    prefixed_name: str   # sent to Claude, e.g. "linear_search"
    raw_name: str        # what the MCP server actually exposes
    description: str
    input_schema: dict[str, Any]
    integration_id: UUID


@dataclass
class Registry:
    """Snapshot built at the start of an agent turn."""
    session: AsyncSession
    tools: list[ExposedTool] = field(default_factory=list)
    # prefixed_name → (integration, raw tool name)
    _by_prefixed: dict[str, tuple[Integration, str]] = field(default_factory=dict)

    def anthropic_tools(self) -> list[dict[str, Any]]:
        return [
            {
                "name": t.prefixed_name,
                "description": t.description,
                "input_schema": t.input_schema,
            }
            for t in self.tools
        ]

    async def call(self, prefixed_name: str, arguments: dict[str, Any]) -> str:
        entry = self._by_prefixed.get(prefixed_name)
        if entry is None:
            raise McpError(f"unknown tool {prefixed_name!r}")
        integration, raw_name = entry

        async def do_call(token: str | None) -> str:
            return await mcp_client.call_tool(
                integration.server_url,
                raw_name,
                arguments,
                api_key=token,
                transport=integration.transport.value,
            )

        return await _with_refresh(self.session, integration, do_call)


async def _bearer_for(integration: Integration) -> str | None:
    """Return the bearer token to send for this integration, if any."""
    if integration.auth_type == IntegrationAuthType.api_key:
        if not integration.auth_ciphertext:
            return None
        return decrypt(integration.auth_ciphertext)
    if integration.auth_type == IntegrationAuthType.oauth:
        return oauth.access_token_for(integration)
    return None


async def _with_refresh(
    session: AsyncSession,
    integration: Integration,
    fn: Callable[[str | None], Awaitable[str]],
) -> str:
    """Run `fn(token)` once. If it fails and the integration is OAuth-based,
    refresh the access token and retry one time."""
    token = await _bearer_for(integration)
    try:
        return await fn(token)
    except McpError as exc:
        if integration.auth_type != IntegrationAuthType.oauth:
            raise
        refresh_token = oauth.refresh_token_for(integration)
        if not refresh_token:
            raise
        client = await session.scalar(
            select(OAuthClient).where(OAuthClient.server_url == integration.server_url)
        )
        if client is None:
            raise
        try:
            tokens = await oauth.refresh(client, refresh_token)
        except oauth.OAuthError as refresh_exc:
            logger.warning("oauth refresh failed for integration %s: %s", integration.id, refresh_exc)
            raise exc
        oauth.store_tokens(integration, tokens)
        await session.commit()
        return await fn(tokens.access_token)


def _cache_fresh(integration: Integration) -> bool:
    last = integration.last_tools_fetched_at
    if last is None or integration.tools_cache is None:
        return False
    if last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    age = (datetime.now(timezone.utc) - last).total_seconds()
    return age < TOOLS_CACHE_TTL_S


def _cached_tools(integration: Integration) -> list[ToolDescriptor]:
    return [
        ToolDescriptor(
            name=entry["name"],
            description=entry.get("description", ""),
            input_schema=entry.get("input_schema") or {"type": "object"},
        )
        for entry in (integration.tools_cache or [])
    ]


def _store_cache(integration: Integration, tools: list[ToolDescriptor]) -> None:
    integration.tools_cache = [
        {"name": t.name, "description": t.description, "input_schema": t.input_schema}
        for t in tools
    ]
    integration.last_tools_fetched_at = datetime.now(timezone.utc)


async def build_for_user(session: AsyncSession, user_id: UUID) -> Registry:
    """Fetch the user's active integrations and build a combined tool list."""
    rows = (
        await session.scalars(
            select(Integration).where(
                Integration.user_id == user_id,
                Integration.status == IntegrationStatus.active,
            )
        )
    ).all()

    registry = Registry(session=session)
    touched = False

    for integration in rows:
        tools = _cached_tools(integration) if _cache_fresh(integration) else None
        if tools is None:
            async def _list(token: str | None, server=integration.server_url):
                # mcp_client.list_tools returns a list, not a string — wrap so
                # we can reuse _with_refresh.
                return await mcp_client.list_tools(server, api_key=token)

            try:
                # _with_refresh's signature returns str — fine to ignore for
                # list since list_tools doesn't fit, do it inline:
                bearer = await _bearer_for(integration)
                try:
                    tools = await mcp_client.list_tools(integration.server_url, api_key=bearer, transport=integration.transport.value)
                except McpError as first_exc:
                    if integration.auth_type == IntegrationAuthType.oauth:
                        refresh_token = oauth.refresh_token_for(integration)
                        client = await session.scalar(
                            select(OAuthClient).where(OAuthClient.server_url == integration.server_url)
                        )
                        if refresh_token and client is not None:
                            try:
                                tokens = await oauth.refresh(client, refresh_token)
                            except oauth.OAuthError:
                                raise first_exc
                            oauth.store_tokens(integration, tokens)
                            tools = await mcp_client.list_tools(
                                integration.server_url, api_key=tokens.access_token, transport=integration.transport.value,
                            )
                            touched = True
                        else:
                            raise
                    else:
                        raise
            except McpError as exc:
                integration.status = IntegrationStatus.error
                integration.status_detail = str(exc)[:500]
                touched = True
                continue
            _store_cache(integration, tools)
            touched = True

        for tool in tools:
            prefixed = f"{integration.slug}_{tool.name}"[:64]
            registry.tools.append(
                ExposedTool(
                    prefixed_name=prefixed,
                    raw_name=tool.name,
                    description=tool.description,
                    input_schema=tool.input_schema,
                    integration_id=integration.id,
                )
            )
            registry._by_prefixed[prefixed] = (integration, tool.name)

    if touched:
        await session.commit()

    return registry
