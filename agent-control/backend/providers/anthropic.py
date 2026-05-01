"""Anthropic (Claude) provider.

Talks to the Messages API over raw httpx — same pattern as MistralProvider, no
extra SDK dependency. Splits the orchestrator's system+user+assistant message
stream into Anthropic's (system=…, messages=[user/assistant…]) shape and adds
a prompt-cache breakpoint on the static system prompt for cost/latency wins.
"""

import logging

import httpx

from config import settings
from core.constants import ANTHROPIC_API_URL, ANTHROPIC_API_VERSION
from providers._parsing import parse_raw_content

logger = logging.getLogger("omnift.providers.anthropic")


def _split_system(messages: list[dict]) -> tuple[str, list[dict]]:
    """Extract a single concatenated system prompt and return the remaining turns."""
    system_parts: list[str] = []
    turns: list[dict] = []
    for msg in messages:
        role = msg.get("role")
        content = msg.get("content", "")
        if role == "system":
            if content:
                system_parts.append(content)
        elif role in ("user", "assistant"):
            turns.append({"role": role, "content": content})
    return "\n\n".join(system_parts), turns


class AnthropicProvider:
    """Call Claude via the Messages API directly or via Supabase proxy."""

    def __init__(self, http_client: httpx.AsyncClient):
        self._http_client = http_client

    async def call(self, messages: list[dict], auth_token: str | None = None) -> dict:
        system_text, turns = _split_system(messages)

        # Cache the (mostly-static) system prompt to cut cost + latency across
        # agentic-loop turns. Ephemeral cache = ~5 min TTL, perfect for a session.
        system_blocks = [{"type": "text", "text": system_text}]
        if system_text:
            system_blocks[0]["cache_control"] = {"type": "ephemeral"}

        payload = {
            "model": settings.anthropic_model,
            "max_tokens": settings.orchestrator_max_tokens,
            "temperature": 0.1,
            "system": system_blocks,
            "messages": turns or [{"role": "user", "content": "(no input)"}],
        }

        if settings.proxy_enabled and auth_token:
            url = f"{settings.proxy_base_url}/chat-completions"
            headers = {
                "Authorization": f"Bearer {auth_token}",
                "Content-Type": "application/json",
                "anthropic-version": ANTHROPIC_API_VERSION,
            }
        else:
            url = ANTHROPIC_API_URL
            headers = {
                "x-api-key": settings.anthropic_api_key,
                "anthropic-version": ANTHROPIC_API_VERSION,
                "Content-Type": "application/json",
            }

        response = await self._http_client.post(url, json=payload, headers=headers)
        response.raise_for_status()
        data = response.json()

        text = ""
        for block in data.get("content", []):
            if block.get("type") == "text":
                text += block.get("text", "")

        usage = data.get("usage", {})
        if usage:
            logger.debug(
                "claude tokens: in=%s cache_read=%s cache_write=%s out=%s",
                usage.get("input_tokens"),
                usage.get("cache_read_input_tokens"),
                usage.get("cache_creation_input_tokens"),
                usage.get("output_tokens"),
            )

        return parse_raw_content(text, "anthropic")
