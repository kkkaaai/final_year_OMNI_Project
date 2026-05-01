"""
OAuth 2.1 + PKCE + Dynamic Client Registration for MCP servers.

Implements the subset MCP servers actually need:
  - discover() reads /.well-known/oauth-authorization-server
  - register() does DCR (POST to registration_endpoint), caches the client
  - build_auth_url() returns the authorize URL with PKCE challenge
  - exchange_code() turns an authorization code into tokens
  - refresh() rotates an expired access token

Spec refs: RFC 8414 (metadata), RFC 7591 (DCR), RFC 7636 (PKCE), RFC 8252.
"""

from __future__ import annotations

import base64
import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlencode, urlparse, urlunparse

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import secrets as secret_store
from app.models import Integration, OAuthClient

DEFAULT_SCOPES = ""  # most MCP servers don't require explicit scopes
TIMEOUT_S = 30.0


class OAuthError(RuntimeError):
    pass


@dataclass(frozen=True)
class Metadata:
    issuer: str
    authorization_endpoint: str
    token_endpoint: str
    registration_endpoint: str | None


@dataclass(frozen=True)
class TokenSet:
    access_token: str
    refresh_token: str | None
    expires_at: datetime | None  # absolute, UTC


def _well_known_url(server_url: str) -> str:
    """Build the well-known URL from the MCP server URL.

    Per RFC 8414 the well-known is appended to the issuer's *origin*. MCP
    servers commonly live at a path like /mcp; the metadata is at the
    server root.
    """
    parsed = urlparse(server_url)
    return urlunparse((parsed.scheme, parsed.netloc, "/.well-known/oauth-authorization-server", "", "", ""))


async def discover(server_url: str) -> Metadata:
    url = _well_known_url(server_url)
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_S) as client:
            resp = await client.get(url)
    except httpx.HTTPError as exc:
        raise OAuthError(f"discover network error: {exc}") from exc
    if resp.status_code >= 400:
        raise OAuthError(f"discover {resp.status_code} from {url}: {resp.text[:200]}")

    data = resp.json()
    try:
        return Metadata(
            issuer=data["issuer"],
            authorization_endpoint=data["authorization_endpoint"],
            token_endpoint=data["token_endpoint"],
            registration_endpoint=data.get("registration_endpoint"),
        )
    except KeyError as exc:
        raise OAuthError(f"discovery missing field: {exc}") from exc


async def get_or_register_client(
    session: AsyncSession,
    server_url: str,
    redirect_uri: str,
) -> OAuthClient:
    """Return a cached DCR client for `server_url` or register a new one."""
    cached = await session.scalar(select(OAuthClient).where(OAuthClient.server_url == server_url))
    if cached is not None:
        return cached

    metadata = await discover(server_url)
    if metadata.registration_endpoint is None:
        raise OAuthError(
            "server doesn't expose a registration_endpoint — DCR is required "
            "in this build. Some servers need manual client registration."
        )

    body = {
        "client_name": "OMNI",
        "redirect_uris": [redirect_uri],
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "token_endpoint_auth_method": "none",  # public client; PKCE-only
    }
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_S) as client:
            resp = await client.post(metadata.registration_endpoint, json=body)
    except httpx.HTTPError as exc:
        raise OAuthError(f"DCR network error: {exc}") from exc
    if resp.status_code >= 400:
        raise OAuthError(f"DCR {resp.status_code}: {resp.text[:200]}")

    data = resp.json()
    client_secret = data.get("client_secret")
    row = OAuthClient(
        server_url=server_url,
        client_id=data["client_id"],
        client_secret_ciphertext=secret_store.encrypt(client_secret) if client_secret else None,
        authorization_endpoint=metadata.authorization_endpoint,
        token_endpoint=metadata.token_endpoint,
        registration_response=data,
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


def _pkce_pair() -> tuple[str, str]:
    """Return (code_verifier, code_challenge) per RFC 7636 S256."""
    verifier = secrets.token_urlsafe(64)[:96]  # 43-128 chars
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode("ascii")).digest()
    ).decode("ascii").rstrip("=")
    return verifier, challenge


def build_auth_url(
    client: OAuthClient,
    redirect_uri: str,
    state: str,
    code_verifier: str,
    scope: str = DEFAULT_SCOPES,
) -> str:
    """Construct the authorization URL the user gets redirected to."""
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(code_verifier.encode("ascii")).digest()
    ).decode("ascii").rstrip("=")
    params = {
        "response_type": "code",
        "client_id": client.client_id,
        "redirect_uri": redirect_uri,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "state": state,
    }
    if scope:
        params["scope"] = scope
    return f"{client.authorization_endpoint}?{urlencode(params)}"


def new_pkce_verifier() -> str:
    return _pkce_pair()[0]


async def exchange_code(
    client: OAuthClient,
    redirect_uri: str,
    code: str,
    code_verifier: str,
) -> TokenSet:
    secret = (
        secret_store.decrypt(client.client_secret_ciphertext)
        if client.client_secret_ciphertext else None
    )
    body: dict[str, Any] = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
        "client_id": client.client_id,
        "code_verifier": code_verifier,
    }
    if secret is not None:
        body["client_secret"] = secret
    return await _post_token(client.token_endpoint, body)


async def refresh(client: OAuthClient, refresh_token: str) -> TokenSet:
    secret = (
        secret_store.decrypt(client.client_secret_ciphertext)
        if client.client_secret_ciphertext else None
    )
    body: dict[str, Any] = {
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
        "client_id": client.client_id,
    }
    if secret is not None:
        body["client_secret"] = secret
    return await _post_token(client.token_endpoint, body)


async def _post_token(endpoint: str, body: dict[str, Any]) -> TokenSet:
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_S) as client:
            resp = await client.post(
                endpoint,
                data=body,
                headers={"Accept": "application/json"},
            )
    except httpx.HTTPError as exc:
        raise OAuthError(f"token network error: {exc}") from exc
    if resp.status_code >= 400:
        raise OAuthError(f"token {resp.status_code}: {resp.text[:200]}")

    data = resp.json()
    expires_in = data.get("expires_in")
    expires_at = (
        datetime.now(timezone.utc) + timedelta(seconds=int(expires_in))
        if expires_in else None
    )
    if "access_token" not in data:
        raise OAuthError(f"token response missing access_token: {data}")
    return TokenSet(
        access_token=data["access_token"],
        refresh_token=data.get("refresh_token"),
        expires_at=expires_at,
    )


def store_tokens(integration: Integration, tokens: TokenSet) -> None:
    integration.access_token_ciphertext = secret_store.encrypt(tokens.access_token)
    if tokens.refresh_token:
        integration.refresh_token_ciphertext = secret_store.encrypt(tokens.refresh_token)
    integration.token_expires_at = tokens.expires_at


def access_token_for(integration: Integration) -> str | None:
    if not integration.access_token_ciphertext:
        return None
    return secret_store.decrypt(integration.access_token_ciphertext)


def refresh_token_for(integration: Integration) -> str | None:
    if not integration.refresh_token_ciphertext:
        return None
    return secret_store.decrypt(integration.refresh_token_ciphertext)
