"""Mistral API provider."""

import logging

import httpx

from config import settings
from core.constants import MISTRAL_API_URL
from providers._parsing import parse_model_response

logger = logging.getLogger("omnift.providers.mistral")


class MistralProvider:
    """Call Mistral API directly or via Supabase proxy (production builds)."""

    def __init__(self, http_client: httpx.AsyncClient):
        self._http_client = http_client

    async def call(self, messages: list[dict], auth_token: str | None = None) -> dict:
        payload = {
            "model": settings.mistral_model,
            "messages": messages,
            "max_tokens": settings.orchestrator_max_tokens,
            "temperature": 0.1,
            "stream": False,
            "response_format": {"type": "json_object"},
        }

        if settings.proxy_enabled and auth_token:
            url = f"{settings.proxy_base_url}/chat-completions"
            headers = {
                "Authorization": f"Bearer {auth_token}",
                "Content-Type": "application/json",
            }
        else:
            url = MISTRAL_API_URL
            headers = {
                "Authorization": f"Bearer {settings.mistral_api_key}",
                "Content-Type": "application/json",
            }

        response = await self._http_client.post(url, json=payload, headers=headers)
        response.raise_for_status()

        return parse_model_response(response.json())
