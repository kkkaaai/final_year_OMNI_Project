"""Ollama local model provider."""

import logging

import httpx

from config import settings
from providers._parsing import parse_raw_content, reformat_for_training

logger = logging.getLogger("omnift.providers.ollama")


class OllamaProvider:
    """Call the fine-tuned model via local Ollama."""

    def __init__(self, http_client: httpx.AsyncClient):
        self._http_client = http_client

    async def call(self, messages: list[dict], auth_token: str | None = None) -> dict:
        ollama_messages = reformat_for_training(messages)

        payload = {
            "model": settings.ollama_model,
            "messages": ollama_messages,
            "stream": False,
            "options": {
                "temperature": 0.1,
                "num_predict": settings.orchestrator_max_tokens,
                "num_ctx": 4096,
            },
        }

        response = await self._http_client.post(settings.ollama_url, json=payload)
        response.raise_for_status()

        data = response.json()
        if "error" in data:
            logger.error("Ollama error: %s", data["error"])
            return {"action_type": "done", "thought": "Ollama error", "parameters": {"summary": str(data["error"])[:500]}}

        content = data.get("message", {}).get("content", "")
        return parse_raw_content(content, "Ollama")
