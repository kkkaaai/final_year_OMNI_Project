"""
Inbound API. Lets an external service (dev's own agent, webhook receiver, cron)
push a message into a user's thread using a long-lived API token.

Mirrors Poke's `/api/v1/inbound/api-message`: one endpoint, Bearer auth, the
body becomes context for the agent, and the agent replies normally.
"""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.turn import run_turn
from app.auth import api_tokens
from app.db import get_session
from app.models import Message, MessageRole, User
from app.ws.hub import hub

router = APIRouter(prefix="/api/inbound", tags=["inbound"])


class InboundMessage(BaseModel):
    content: str = Field(min_length=1, max_length=8000)


def _message_event(msg: Message) -> dict:
    return {
        "type": "message",
        "id": str(msg.id),
        "role": msg.role.value,
        "content": msg.content,
        "created_at": msg.created_at.isoformat(),
    }


async def _user_from_request(request: Request, session: AsyncSession) -> User:
    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing bearer token")
    token = auth[7:].strip()
    user = await api_tokens.find_user_by_token(session, token)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid token")
    return user


@router.post("/message")
async def inbound_message(
    body: InboundMessage,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> dict:
    user = await _user_from_request(request, session)

    user_msg = Message(user_id=user.id, role=MessageRole.user, content=body.content)
    session.add(user_msg)
    await session.commit()
    await session.refresh(user_msg)
    await hub.broadcast(user.id, _message_event(user_msg))

    assistant_msg = await run_turn(user.id, session)
    await hub.broadcast(user.id, _message_event(assistant_msg))

    return {
        "user_message_id": str(user_msg.id),
        "assistant_message_id": str(assistant_msg.id),
    }
