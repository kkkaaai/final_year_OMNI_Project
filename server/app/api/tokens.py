from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import api_tokens
from app.auth.deps import get_current_user
from app.db import get_session
from app.models import ApiToken, User

router = APIRouter(prefix="/api/tokens", tags=["tokens"])


class CreateTokenRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class TokenListItem(BaseModel):
    id: UUID
    name: str
    prefix: str
    created_at: datetime
    last_used_at: datetime | None


class NewTokenResponse(TokenListItem):
    # Returned once at creation — never again.
    token: str


@router.post("", response_model=NewTokenResponse, status_code=status.HTTP_201_CREATED)
async def create_token(
    body: CreateTokenRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> NewTokenResponse:
    minted = api_tokens.mint()
    row = ApiToken(
        user_id=user.id,
        name=body.name.strip(),
        token_hash=minted.token_hash,
        prefix=minted.prefix,
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return NewTokenResponse(
        id=row.id,
        name=row.name,
        prefix=row.prefix,
        created_at=row.created_at,
        last_used_at=row.last_used_at,
        token=minted.plaintext,
    )


@router.get("", response_model=list[TokenListItem])
async def list_tokens(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[TokenListItem]:
    rows = (
        await session.scalars(
            select(ApiToken)
            .where(ApiToken.user_id == user.id)
            .order_by(ApiToken.created_at.desc())
        )
    ).all()
    return [
        TokenListItem(
            id=r.id,
            name=r.name,
            prefix=r.prefix,
            created_at=r.created_at,
            last_used_at=r.last_used_at,
        )
        for r in rows
    ]


@router.delete("/{token_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_token(
    token_id: UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    row = await session.get(ApiToken, token_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "token not found")
    await session.delete(row)
    await session.commit()
