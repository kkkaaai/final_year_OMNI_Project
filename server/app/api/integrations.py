import re
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, HttpUrl
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.mcp import client as mcp_client
from app.agent.mcp.client import McpError
from app.auth import secrets as secret_store
from app.auth.deps import get_current_user
from app.db import get_session
from app.models import (
    Integration,
    IntegrationAuthType,
    IntegrationStatus,
    IntegrationTransport,
    User,
)

router = APIRouter(prefix="/api/integrations", tags=["integrations"])

_SLUG_RE = re.compile(r"[^a-z0-9]+")


def _slugify(name: str) -> str:
    slug = _SLUG_RE.sub("_", name.lower()).strip("_")
    return slug[:40] or "integration"


class CreateIntegration(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    server_url: HttpUrl
    transport: IntegrationTransport = IntegrationTransport.streamable_http
    auth_type: IntegrationAuthType = IntegrationAuthType.none
    auth_value: str | None = Field(default=None, max_length=500)


class IntegrationOut(BaseModel):
    id: UUID
    name: str
    slug: str
    server_url: str
    transport: IntegrationTransport
    auth_type: IntegrationAuthType
    status: IntegrationStatus
    status_detail: str | None
    tool_count: int
    created_at: datetime
    last_tools_fetched_at: datetime | None


def _to_out(row: Integration) -> IntegrationOut:
    return IntegrationOut(
        id=row.id,
        name=row.name,
        slug=row.slug,
        server_url=row.server_url,
        transport=row.transport,
        auth_type=row.auth_type,
        status=row.status,
        status_detail=row.status_detail,
        tool_count=len(row.tools_cache or []),
        created_at=row.created_at,
        last_tools_fetched_at=row.last_tools_fetched_at,
    )


async def _probe_and_cache(row: Integration) -> None:
    """Fetch the tool list to validate the connection; update cache + status."""
    api_key = None
    if row.auth_type == IntegrationAuthType.api_key and row.auth_ciphertext:
        api_key = secret_store.decrypt(row.auth_ciphertext)

    try:
        tools = await mcp_client.list_tools(row.server_url, api_key=api_key, transport=row.transport.value)
    except McpError as exc:
        row.status = IntegrationStatus.error
        row.status_detail = str(exc)[:500]
        row.tools_cache = []
        return

    row.tools_cache = [
        {"name": t.name, "description": t.description, "input_schema": t.input_schema}
        for t in tools
    ]
    row.last_tools_fetched_at = datetime.now(timezone.utc)
    row.status = IntegrationStatus.active
    row.status_detail = None


@router.post("", response_model=IntegrationOut, status_code=status.HTTP_201_CREATED)
async def create_integration(
    body: CreateIntegration,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> IntegrationOut:
    if body.auth_type == IntegrationAuthType.api_key and not body.auth_value:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "auth_value required for api_key")

    ciphertext = None
    if body.auth_type == IntegrationAuthType.api_key and body.auth_value:
        ciphertext = secret_store.encrypt(body.auth_value)

    # OAuth integrations land in a "disabled" pre-auth state; the dashboard
    # immediately follows up with /oauth/start to drive the user through the
    # auth flow. Probing tools now would just 401.
    initial_status = (
        IntegrationStatus.disabled
        if body.auth_type == IntegrationAuthType.oauth
        else IntegrationStatus.active
    )
    row = Integration(
        user_id=user.id,
        name=body.name.strip(),
        slug=_slugify(body.name),
        server_url=str(body.server_url),
        transport=body.transport,
        auth_type=body.auth_type,
        auth_ciphertext=ciphertext,
        status=initial_status,
    )
    session.add(row)
    await session.flush()  # need an id + created_at before probing

    if body.auth_type != IntegrationAuthType.oauth:
        await _probe_and_cache(row)

    await session.commit()
    await session.refresh(row)
    return _to_out(row)


@router.get("", response_model=list[IntegrationOut])
async def list_integrations(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[IntegrationOut]:
    rows = (
        await session.scalars(
            select(Integration)
            .where(Integration.user_id == user.id)
            .order_by(Integration.created_at.desc())
        )
    ).all()
    return [_to_out(r) for r in rows]


@router.post("/{integration_id}/refresh", response_model=IntegrationOut)
async def refresh_integration(
    integration_id: UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> IntegrationOut:
    row = await session.get(Integration, integration_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "integration not found")
    await _probe_and_cache(row)
    await session.commit()
    await session.refresh(row)
    return _to_out(row)


@router.delete("/{integration_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_integration(
    integration_id: UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    row = await session.get(Integration, integration_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "integration not found")
    await session.delete(row)
    await session.commit()
