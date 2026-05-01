from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import get_current_user
from app.db import get_session
from app.models import Message, MessageRole, User

router = APIRouter(prefix="/messages", tags=["messages"])


class MessageOut(BaseModel):
    id: UUID
    role: MessageRole
    content: str
    created_at: datetime


@router.get("", response_model=list[MessageOut])
async def list_messages(
    limit: int = Query(50, ge=1, le=200),
    before: datetime | None = Query(None, description="Return messages strictly older than this timestamp."),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[MessageOut]:
    stmt = select(Message).where(Message.user_id == user.id)
    if before is not None:
        stmt = stmt.where(Message.created_at < before)
    stmt = stmt.order_by(Message.created_at.desc()).limit(limit)

    rows = (await session.scalars(stmt)).all()
    rows = list(reversed(rows))
    return [MessageOut(id=m.id, role=m.role, content=m.content, created_at=m.created_at) for m in rows]
