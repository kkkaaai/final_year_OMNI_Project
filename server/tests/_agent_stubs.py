"""Shared helpers for faking the Anthropic client in tests."""

from typing import Any, Callable

from app.agent.anthropic import AnthropicResponse, ToolUse


def plain_text_stub(text: str, *, capture: dict | None = None) -> Callable:
    """Return an async fake `complete` that emits a single end_turn response."""

    async def fake_complete(system: str, messages: list, tools: list | None = None) -> AnthropicResponse:
        if capture is not None:
            capture["system"] = system
            capture["messages"] = messages
            capture["tools"] = tools
        return AnthropicResponse(stop_reason="end_turn", text=text)

    return fake_complete


def tool_then_text_stub(
    tool_name: str,
    tool_input: dict[str, Any],
    final_text: str,
) -> Callable:
    """Emit tool_use on call #1, then end_turn with final_text on call #2."""
    calls = {"n": 0}

    async def fake_complete(system: str, messages: list, tools: list | None = None) -> AnthropicResponse:
        calls["n"] += 1
        if calls["n"] == 1:
            tu = ToolUse(id="toolu_stub", name=tool_name, input=tool_input)
            return AnthropicResponse(
                stop_reason="tool_use",
                text="",
                tool_uses=[tu],
                raw_content=[{"type": "tool_use", "id": tu.id, "name": tu.name, "input": tu.input}],
            )
        return AnthropicResponse(stop_reason="end_turn", text=final_text)

    return fake_complete
