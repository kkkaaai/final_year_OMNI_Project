"""Provider factory — returns the right provider based on config."""

import httpx

from config import settings
from providers.base import ModelProvider
from providers.ollama import OllamaProvider
from providers.hf_endpoint import HFEndpointProvider
from providers.mistral import MistralProvider
from providers.anthropic import AnthropicProvider


def get_provider(http_client: httpx.AsyncClient) -> ModelProvider:
    """Return the configured model provider."""
    if settings.model_provider == "ollama":
        return OllamaProvider(http_client)
    if settings.model_provider == "mistral":
        return MistralProvider(http_client)
    if settings.model_provider == "anthropic":
        return AnthropicProvider(http_client)
    return HFEndpointProvider(http_client)
