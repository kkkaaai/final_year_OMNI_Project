"""
OAuth start + callback for MCP integrations.

The flow is split across two routes:
  - POST /api/integrations/{id}/oauth/start  — auth'd; returns the auth_url
    the dashboard opens in a popup, plus a short-lived `state` we'll
    correlate at callback time.
  - GET /api/integrations/oauth/callback?code&state — public; the upstream
    server redirects here. We exchange the code, store tokens, and bounce
    the user to the dashboard.
"""

from __future__ import annotations

import secrets as py_secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.mcp import client as mcp_client
from app.agent.mcp import oauth
from app.agent.mcp.client import McpError
from app.auth.deps import get_current_user
from app.config import settings
from app.db import get_session
from app.models import (
    Integration,
    IntegrationAuthType,
    IntegrationStatus,
    OAuthState,
    User,
)

router = APIRouter(prefix="/api/integrations", tags=["integrations-oauth"])

CALLBACK_PATH = "/api/integrations/oauth/callback"
STATE_TTL_MINUTES = 10


def _redirect_uri() -> str:
    return f"{settings.public_base_url.rstrip('/')}{CALLBACK_PATH}"


class OAuthStartResponse(BaseModel):
    auth_url: str
    state: str


@router.post("/{integration_id}/oauth/start", response_model=OAuthStartResponse)
async def oauth_start(
    integration_id: UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> OAuthStartResponse:
    integration = await session.get(Integration, integration_id)
    if integration is None or integration.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "integration not found")
    if integration.auth_type != IntegrationAuthType.oauth:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "integration is not OAuth")

    redirect_uri = _redirect_uri()
    try:
        client = await oauth.get_or_register_client(session, integration.server_url, redirect_uri)
    except oauth.OAuthError as exc:
        integration.status = IntegrationStatus.error
        integration.status_detail = f"oauth setup: {exc}"[:500]
        await session.commit()
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from exc

    code_verifier = oauth.new_pkce_verifier()
    state = py_secrets.token_urlsafe(32)
    session.add(
        OAuthState(
            state=state,
            integration_id=integration.id,
            code_verifier=code_verifier,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=STATE_TTL_MINUTES),
        )
    )
    await session.commit()

    return OAuthStartResponse(
        auth_url=oauth.build_auth_url(client, redirect_uri, state, code_verifier),
        state=state,
    )


_SUCCESS_HTML = """
<!doctype html>
<html><head><meta charset="utf-8"><title>OMNI — connected</title>
<style>
body { font-family: -apple-system, system-ui, sans-serif; background: #f9f6f2; color: #4a4238;
       display: flex; align-items: center; justify-content: center; height: 100vh; margin: 0; }
.card { background: white; border: 1px solid #e0d9d0; border-radius: 12px; padding: 32px;
        max-width: 360px; text-align: center; }
h1 { font-family: Fraunces, Georgia, serif; color: #1e1a15; margin: 0 0 8px; }
p { color: #7a7062; }
</style></head>
<body><div class="card">
<h1>connected</h1>
<p>__INTEGRATION_NAME__ is now wired into your OMNI. You can close this window.</p>
<script>setTimeout(() => window.close(), 1500);</script>
</div></body></html>
"""


_FAIL_HTML = """
<!doctype html>
<html><head><meta charset="utf-8"><title>OMNI — connection failed</title>
<style>
body { font-family: -apple-system, system-ui, sans-serif; background: #f9f6f2; color: #4a4238;
       display: flex; align-items: center; justify-content: center; height: 100vh; margin: 0; }
.card { background: white; border: 1px solid #c47a50; border-radius: 12px; padding: 32px;
        max-width: 480px; }
h1 { font-family: Fraunces, Georgia, serif; color: #8b5252; margin: 0 0 8px; }
pre { background: #f0ece6; padding: 12px; border-radius: 8px; font-size: 0.85em;
      overflow-x: auto; }
</style></head>
<body><div class="card">
<h1>connection failed</h1>
<p>__MESSAGE__</p>
<pre>__DETAIL__</pre>
</div></body></html>
"""


def _success_page(integration_name: str) -> HTMLResponse:
    safe_name = integration_name.replace("<", "&lt;")
    return HTMLResponse(_SUCCESS_HTML.replace("__INTEGRATION_NAME__", safe_name))


def _fail_page(message: str, detail: str = "") -> HTMLResponse:
    safe_msg = message.replace("<", "&lt;")
    safe_detail = (detail or "").replace("<", "&lt;")
    body = _FAIL_HTML.replace("__MESSAGE__", safe_msg).replace("__DETAIL__", safe_detail)
    return HTMLResponse(body, status_code=400)


@router.get("/oauth/callback", response_model=None)
async def oauth_callback(
    code: str | None = Query(None),
    state: str | None = Query(None),
    error: str | None = Query(None),
    error_description: str | None = Query(None),
    session: AsyncSession = Depends(get_session),
) -> HTMLResponse | RedirectResponse:
    if error:
        return _fail_page("upstream auth refused", f"{error}: {error_description or ''}")
    if not code or not state:
        return _fail_page("missing code/state in callback", "the upstream redirected without the parameters we need.")

    state_row = await session.get(OAuthState, state)
    if state_row is None:
        return _fail_page("login expired", "open the dashboard and try connecting again.")
    expires_at = state_row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < datetime.now(timezone.utc):
        await session.delete(state_row)
        await session.commit()
        return _fail_page("login expired", "open the dashboard and try connecting again.")

    integration = await session.get(Integration, state_row.integration_id)
    if integration is None:
        await session.delete(state_row)
        await session.commit()
        return _fail_page("integration deleted mid-flow", "")

    client = await session.scalar(
        select(__import__("app.models", fromlist=["OAuthClient"]).OAuthClient).where(
            __import__("app.models", fromlist=["OAuthClient"]).OAuthClient.server_url == integration.server_url
        )
    )
    if client is None:
        return _fail_page("oauth client missing", "DCR cache vanished. Re-add the integration.")

    redirect_uri = _redirect_uri()
    try:
        tokens = await oauth.exchange_code(client, redirect_uri, code, state_row.code_verifier)
    except oauth.OAuthError as exc:
        integration.status = IntegrationStatus.error
        integration.status_detail = f"token exchange: {exc}"[:500]
        await session.delete(state_row)
        await session.commit()
        return _fail_page("token exchange failed", str(exc))

    oauth.store_tokens(integration, tokens)
    integration.status = IntegrationStatus.active
    integration.status_detail = None
    await session.delete(state_row)

    # Probe tools immediately so the dashboard shows tool count.
    try:
        tools = await mcp_client.list_tools(integration.server_url, api_key=tokens.access_token, transport=integration.transport.value)
        integration.tools_cache = [
            {"name": t.name, "description": t.description, "input_schema": t.input_schema}
            for t in tools
        ]
        integration.last_tools_fetched_at = datetime.now(timezone.utc)
    except McpError as exc:
        integration.status = IntegrationStatus.error
        integration.status_detail = f"tools probe: {exc}"[:500]

    await session.commit()
    await session.refresh(integration)

    # Clean up expired states opportunistically.
    await session.execute(
        delete(OAuthState).where(OAuthState.expires_at < datetime.now(timezone.utc))
    )
    await session.commit()

    return _success_page(integration.name)
