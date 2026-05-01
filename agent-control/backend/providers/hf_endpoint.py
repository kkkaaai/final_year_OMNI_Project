"""HuggingFace Inference Endpoint provider (also used for Supabase proxy)."""

import logging

import httpx

from config import settings
from providers._parsing import parse_raw_content, reformat_for_training

logger = logging.getLogger("omnift.providers.hf")


class HFEndpointProvider:
    """Call the fine-tuned model via HF Inference Endpoint or Supabase proxy."""

    def __init__(self, http_client: httpx.AsyncClient):
        self._http_client = http_client

    async def call(self, messages: list[dict], auth_token: str | None = None) -> dict:
        hf_messages = reformat_for_training(messages)

        payload = {
            "model": settings.hf_model_name,
            "messages": hf_messages,
            "max_tokens": settings.orchestrator_max_tokens,
            "temperature": 0.1,
            "stream": False,
        }

        if settings.proxy_enabled and auth_token:
            url = f"{settings.proxy_base_url}/chat-completions"
            headers = {
                "Authorization": f"Bearer {auth_token}",
                "Content-Type": "application/json",
            }
        else:
            url = settings.hf_endpoint_url
            headers = {
                "Authorization": f"Bearer {settings.hf_api_key}",
                "Content-Type": "application/json",
            }

        response = await self._http_client.post(url, json=payload, headers=headers)
        response.raise_for_status()

        data = response.json()
        content = data["choices"][0]["message"]["content"]
        return parse_raw_content(content, "HF endpoint")
