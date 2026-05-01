"""
Long-lived developer API tokens. Format: `omni_live_<32 urlsafe bytes>`.

Only the sha256 hash is stored. Mint returns the plaintext exactly once —
callers relay it to the user, who has to copy it then. If they lose it,
they mint a new one; we can't recover it.
"""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ApiToken, User

TOKEN_PREFIX = "omni_live_"
PREFIX_DISPLAY_LEN = 14  # "omni_live_AbCd"


@dataclass
class MintedToken:
    plaintext: str
    prefix: str
    token_hash: str


def _hash(plaintext: str) -> str:
    return hashlib.sha256(plaintext.encode("utf-8")).hexdigest()


def mint() -> MintedToken:
    body = secrets.token_urlsafe(32)
    plaintext = f"{TOKEN_PREFIX}{body}"
    return MintedToken(
        plaintext=plaintext,
        prefix=plaintext[:PREFIX_DISPLAY_LEN],
        token_hash=_hash(plaintext),
    )


async def find_user_by_token(session: AsyncSession, plaintext: str) -> User | None:
    if not plaintext.startswith(TOKEN_PREFIX):
        return None
    token_hash = _hash(plaintext)
    token = await session.scalar(select(ApiToken).where(ApiToken.token_hash == token_hash))
    if token is None:
        return None
    token.last_used_at = datetime.now(timezone.utc)
    await session.commit()
    return await session.get(User, token.user_id)
