import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import db
from app.agent import anthropic as anthropic_client
from app.agent.turn import HISTORY_WINDOW, run_turn
from app.models import Message, MessageRole, User


async def _seed_user(email: str = "turn@b.com") -> User:
    async with db.SessionLocal() as session:
        user = User(email=email, password_hash="x", name="t")
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return user


async def _seed_messages(user_id, count: int) -> None:
    async with db.SessionLocal() as session:
        for i in range(count):
            role = MessageRole.user if i % 2 == 0 else MessageRole.assistant
            session.add(Message(user_id=user_id, role=role, content=f"m{i}"))
        await session.commit()


@pytest.mark.asyncio
async def test_run_turn_trims_history_to_window(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # `client` is present so the conftest fixture rebinds db.SessionLocal to sqlite.
    user = await _seed_user()
    await _seed_messages(user.id, HISTORY_WINDOW + 10)

    seen: list[int] = []

    async def fake_complete(system, messages, tools=None):
        from app.agent.anthropic import AnthropicResponse
        seen.append(len(messages))
        return AnthropicResponse(stop_reason="end_turn", text="ok")

    monkeypatch.setattr(anthropic_client, "complete", fake_complete)

    async with db.SessionLocal() as session:
        reply = await run_turn(user.id, session)

    assert seen == [HISTORY_WINDOW]
    assert reply.role == MessageRole.assistant
    assert reply.content == "ok"

    # Reply is persisted too.
    async with db.SessionLocal() as session:
        rows = (await session.scalars(select(Message).where(Message.user_id == user.id))).all()
    assert rows[-1].content == "ok"
