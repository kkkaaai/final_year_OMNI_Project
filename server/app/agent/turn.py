import asyncio
import logging
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent import anthropic as anthropic_client
from app.agent.anthropic import AnthropicError, ChatMessage, ToolUse
from app.agent.mcp import registry as mcp_registry
from app.agent.mcp.client import McpError
from app.agent.prompts import SYSTEM_PROMPT
from app.config import settings
from app.models import Message, MessageRole

logger = logging.getLogger(__name__)

HISTORY_WINDOW = 40
FALLBACK_REPLY = "couldn't reach the agent — try again in a moment."


async def run_turn(user_id: UUID, session: AsyncSession) -> Message:
    """
    Generate one assistant reply. Loads the user's integrations, gives their
    MCP tools to Claude, and runs a tool-use loop until the model is done
    (or we hit the iteration cap). Persists only the final assistant text.

    Tool calls and their results live in the in-memory conversation for the
    duration of the turn but aren't stored as rows — they'd clutter history
    and re-appear on the next turn anyway via the registry.
    """
    registry = await mcp_registry.build_for_user(session, user_id)
    history = await _recent_history(session, user_id)
    conversation: list[ChatMessage] = list(history)

    reply_text = ""
    try:
        for _ in range(settings.agent_max_tool_iterations):
            response = await anthropic_client.complete(
                SYSTEM_PROMPT,
                conversation,
                tools=registry.anthropic_tools() or None,
            )

            if response.stop_reason != "tool_use":
                reply_text = response.text or ""
                break

            # Echo Claude's tool_use blocks back as an assistant turn, then
            # append tool_result blocks (one user turn with all results).
            conversation.append(ChatMessage(role="assistant", content=response.raw_content))
            results = await _run_tool_calls(registry, response.tool_uses)
            conversation.append(ChatMessage(role="user", content=results))
        else:
            logger.warning("turn hit tool iteration cap for user=%s", user_id)
            reply_text = "hit my tool-iteration limit — can you rephrase?"
    except AnthropicError as exc:
        logger.warning("anthropic call failed for user=%s: %s", user_id, exc)
        reply_text = FALLBACK_REPLY

    if not reply_text.strip():
        reply_text = FALLBACK_REPLY

    assistant = Message(user_id=user_id, role=MessageRole.assistant, content=reply_text)
    session.add(assistant)
    await session.commit()
    await session.refresh(assistant)
    return assistant


async def _run_tool_calls(
    registry: mcp_registry.Registry, tool_uses: list[ToolUse]
) -> list[dict[str, Any]]:
    async def run_one(tu: ToolUse) -> dict[str, Any]:
        try:
            output = await registry.call(tu.name, tu.input)
            return {"type": "tool_result", "tool_use_id": tu.id, "content": output}
        except McpError as exc:
            logger.warning("tool %s failed: %s", tu.name, exc)
            return {
                "type": "tool_result",
                "tool_use_id": tu.id,
                "content": f"error: {exc}",
                "is_error": True,
            }

    return await asyncio.gather(*(run_one(tu) for tu in tool_uses))


async def _recent_history(session: AsyncSession, user_id: UUID) -> list[ChatMessage]:
    stmt = (
        select(Message)
        .where(Message.user_id == user_id)
        .where(Message.role.in_((MessageRole.user, MessageRole.assistant)))
        .order_by(Message.created_at.desc())
        .limit(HISTORY_WINDOW)
    )
    rows = (await session.scalars(stmt)).all()
    rows = list(reversed(rows))
    return [ChatMessage(role=m.role.value, content=m.content) for m in rows]
