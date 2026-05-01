"""
Application settings loaded from .env file.
"""

from typing import Literal
from urllib.parse import urlparse

from pydantic import field_validator
from pydantic_settings import BaseSettings
from pathlib import Path
import os


class Settings(BaseSettings):
    """OMNI-FT backend configuration."""

    # Fine-tuned model endpoint (HuggingFace Inference Endpoint, vLLM/OpenAI-compatible)
    hf_endpoint_url: str = ""
    hf_api_key: str = ""
    hf_model_name: str = "Kaiyang04/omni-ministral-8b-merged"

    # Mistral API (content generation fallback + testing)
    mistral_api_key: str = ""
    mistral_model: str = "mistral-large-latest"

    # Anthropic API (Claude) — primary brain
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-4-6"

    # Model provider: "ollama" for local fine-tuned, "mistral" API, "hf" endpoint, "anthropic" for Claude
    model_provider: Literal["ollama", "mistral", "hf", "anthropic"] = "ollama"

    # Cloud proxy (Supabase Edge Functions) — used in production builds
    # When enabled, LLM calls go through proxy_base_url with user's auth token
    proxy_enabled: bool = False
    proxy_base_url: str = ""  # e.g. "https://xyz.supabase.co/functions/v1"

    @field_validator("proxy_base_url")
    @classmethod
    def validate_proxy_url(cls, v: str) -> str:
        if not v:
            return v
        parsed = urlparse(v)
        if parsed.scheme != "https":
            raise ValueError("proxy_base_url must use HTTPS")
        if not parsed.hostname or not parsed.hostname.endswith(".supabase.co"):
            raise ValueError("proxy_base_url must be a *.supabase.co host")
        return v

    # Ollama (local fine-tuned model)
    ollama_url: str = "http://localhost:11434/api/chat"
    ollama_model: str = "omni-ministral"

    # OpenAI (embeddings + Whisper)
    openai_api_key: str = ""

    # Workspace
    omni_workspace: str = "~/.omnift/workspace"

    # Model settings
    orchestrator_max_tokens: int = 1024
    memory_max_recall: int = 5
    embedding_model: str = "text-embedding-3-small"
    embedding_dimensions: int = 512

    # IoT / MQTT settings
    mqtt_broker_host: str = "localhost"
    mqtt_broker_port: int = 1883
    zigbee2mqtt_base_topic: str = "zigbee2mqtt"
    iot_enabled: bool = True

    # Execution settings
    cdp_port: int = 9222
    relay_timeout: float = 15.0
    log_level: str = "INFO"
    verification_level: str = "cheap"
    peekaboo_timeout: float = 30.0

    @property
    def workspace_path(self) -> Path:
        return Path(os.path.expanduser(self.omni_workspace))

    # W&B (eval tracking)
    wandb_api_key: str = ""

    class Config:
        # Monorepo layout (per the project README): <repo>/.env is the shared key
        # store across all three products. We check the root first, then allow
        # product-local overrides at agent-control/.env or backend/.env.
        _backend_dir = Path(__file__).resolve().parent             # .../agent-control/backend
        _candidates = [
            _backend_dir.parent.parent / ".env",   # <repo>/.env  (canonical, shared)
            _backend_dir.parent / ".env",          # <repo>/agent-control/.env
            _backend_dir / ".env",                 # <repo>/agent-control/backend/.env
        ]
        env_file = str(next((p for p in _candidates if p.exists()), ""))
        protected_namespaces = ("settings_",)


settings = Settings()
