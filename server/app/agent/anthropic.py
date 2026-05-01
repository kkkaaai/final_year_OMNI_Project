from dataclasses import dataclass, field
from typing import Any

import httpx

from app.config import settings

API_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2023-06-01"


@dataclass(frozen=True)
class ChatMessage:
    role: str  # "user" | "assistant"
    # `content` is either a string or a list of structured blocks (tool_use,
    # tool_result, text). Claude accepts both shapes interchangeably.
    content: str | list[dict[str, Any]]


@dataclass
class ToolUse:
    id: str
    name: str
    input: dict[str, Any]


@dataclass
class AnthropicResponse:
    stop_reason: str  # "end_turn" | "tool_use" | "max_tokens" | "stop_sequence"
    text: str         # concatenated text blocks; may be empty when stop_reason == tool_use
    tool_uses: list[ToolUse] = field(default_factory=list)
    # Raw assistant content blocks — we echo them back verbatim as the next
    # message's assistant turn so Claude can continue the tool loop.
    raw_content: list[dict[str, Any]] = field(default_factory=list)


class AnthropicError(RuntimeError):
    pass


async def complete(
    system: str,
    messages: list[ChatMessage],
    tools: list[dict[str, Any]] | None = None,
) -> AnthropicResponse:
    if not settings.anthropic_api_key:
        raise AnthropicError("ANTHROPIC_API_KEY not configured")

    payload: dict[str, Any] = {
        "model": settings.anthropic_model,
        "max_tokens": settings.anthropic_max_tokens,
        "system": system,
        "messages": [_serialize(m) for m in messages],
    }
    if tools:
        payload["tools"] = tools

    headers = {
        "x-api-key": settings.anthropic_api_key,
        "anthropic-version": API_VERSION,
        "content-type": "application/json",
    }

    try:
        async with httpx.AsyncClient(timeout=settings.anthropic_timeout_seconds) as client:
            response = await client.post(API_URL, json=payload, headers=headers)
    except httpx.HTTPError as exc:
        raise AnthropicError(f"network error: {exc}") from exc

    if response.status_code >= 400:
        raise AnthropicError(f"anthropic {response.status_code}: {response.text[:200]}")

    data = response.json()
    return _parse(data)


def _serialize(m: ChatMessage) -> dict[str, Any]:
    return {"role": m.role, "content": m.content}


def _parse(data: dict[str, Any]) -> AnthropicResponse:
    blocks = data.get("content") or []
    text_parts: list[str] = []
    tool_uses: list[ToolUse] = []
    for block in blocks:
        if block.get("type") == "text":
            text_parts.append(block.get("text", ""))
        elif block.get("type") == "tool_use":
            tool_uses.append(
                ToolUse(
                    id=block["id"],
                    name=block["name"],
                    input=block.get("input") or {},
                )
            )
    return AnthropicResponse(
        stop_reason=data.get("stop_reason", "end_turn"),
        text="".join(text_parts).strip(),
        tool_uses=tool_uses,
        raw_content=blocks,
    )
