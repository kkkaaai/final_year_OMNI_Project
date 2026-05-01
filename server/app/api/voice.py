import logging

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app import db
from app.agent import whisper
from app.agent.turn import run_turn
from app.agent.whisper import WhisperError
from app.auth.deps import get_current_user
from app.db import get_session
from app.models import Message, MessageRole, User
from app.ws.hub import hub

router = APIRouter(prefix="/voice", tags=["voice"])
logger = logging.getLogger(__name__)


def _message_event(msg: Message) -> dict:
    return {
        "type": "message",
        "id": str(msg.id),
        "role": msg.role.value,
        "content": msg.content,
        "created_at": msg.created_at.isoformat(),
    }


def _listening_event(state: str) -> dict:
    return {"type": "listening", "state": state}


@router.post("/begin", status_code=status.HTTP_204_NO_CONTENT)
async def voice_begin(user: User = Depends(get_current_user)) -> None:
    """Daemon calls this on button-down so the phone can show a listening pill."""
    await hub.broadcast(user.id, _listening_event("started"))


@router.post("")
async def voice_upload(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Daemon posts the recorded clip here. Transcribe, persist as a user
    message, broadcast it alongside a listening_stopped event, then run the
    normal agent turn. Listening_stopped is emitted in the failure path too
    so the phone never gets stuck with the indicator on."""
    audio = await file.read()

    try:
        transcript = await whisper.transcribe(audio, filename=file.filename or "clip.wav")
    except WhisperError as exc:
        logger.warning("whisper failed for user=%s: %s", user.id, exc)
        await hub.broadcast(user.id, _listening_event("stopped"))
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "transcription failed") from exc

    user_msg = Message(user_id=user.id, role=MessageRole.user, content=transcript)
    session.add(user_msg)
    await session.commit()
    await session.refresh(user_msg)

    await hub.broadcast(user.id, _listening_event("stopped"))
    await hub.broadcast(user.id, _message_event(user_msg))

    assistant_msg = await run_turn(user.id, session)
    await hub.broadcast(user.id, _message_event(assistant_msg))

    return {
        "transcript": transcript,
        "user_message_id": str(user_msg.id),
        "assistant_message_id": str(assistant_msg.id),
    }
