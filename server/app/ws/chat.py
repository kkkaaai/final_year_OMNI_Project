from uuid import UUID

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status
from sqlalchemy.ext.asyncio import AsyncSession

from app import db
from app.agent.turn import run_turn
from app.auth.deps import get_ws_user
from app.models import Message, MessageRole
from app.ws.hub import hub

router = APIRouter()


def _message_event(msg: Message) -> dict:
    return {
        "type": "message",
        "id": str(msg.id),
        "role": msg.role.value,
        "content": msg.content,
        "created_at": msg.created_at.isoformat(),
    }


async def _persist(session: AsyncSession, user_id: UUID, role: MessageRole, content: str) -> Message:
    msg = Message(user_id=user_id, role=role, content=content)
    session.add(msg)
    await session.commit()
    await session.refresh(msg)
    return msg


@router.websocket("/ws/chat")
async def ws_chat(websocket: WebSocket) -> None:
    await websocket.accept()

    async with db.SessionLocal() as session:
        user = await get_ws_user(websocket, session)
        if user is None:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        user_id = user.id

    await hub.register(user_id, websocket)
    await websocket.send_json({"type": "ready"})

    try:
        while True:
            payload = await websocket.receive_json()
            if payload.get("type") != "message":
                continue
            content = (payload.get("content") or "").strip()
            if not content:
                continue

            async with db.SessionLocal() as session:
                user_msg = await _persist(session, user_id, MessageRole.user, content)
            await hub.broadcast(user_id, _message_event(user_msg))

            async with db.SessionLocal() as session:
                assistant_msg = await run_turn(user_id, session)
            await hub.broadcast(user_id, _message_event(assistant_msg))
    except WebSocketDisconnect:
        pass
    finally:
        await hub.unregister(user_id, websocket)
