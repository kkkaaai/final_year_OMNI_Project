from fastapi import Depends, HTTPException, Request, WebSocket, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.jwt import decode_token
from app.db import get_session
from app.models import User

_bearer = HTTPBearer(auto_error=False)


async def _load_user(session: AsyncSession, token: str | None) -> User | None:
    if not token:
        return None
    user_id = decode_token(token)
    if user_id is None:
        return None
    return await session.get(User, user_id)


async def get_current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    session: AsyncSession = Depends(get_session),
) -> User:
    token = creds.credentials if creds else None
    user = await _load_user(session, token)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid or missing token")
    return user


async def get_ws_user(websocket: WebSocket, session: AsyncSession) -> User | None:
    """
    WebSocket auth. Browsers can't set headers on WS upgrade, so we accept
    ?token=... as the primary channel and fall back to the Authorization header.
    """
    token = websocket.query_params.get("token")
    if not token:
        auth = websocket.headers.get("authorization", "")
        if auth.lower().startswith("bearer "):
            token = auth[7:]
    return await _load_user(session, token)
