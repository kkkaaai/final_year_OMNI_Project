from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


def _env_file() -> str:
    """
    Monorepo convention (the project README): <repo>/.env is the shared secret
    store. Server-local server/.env overrides it when present.
    """
    server_dir = Path(__file__).resolve().parent.parent
    candidates = [
        server_dir / ".env",
        server_dir.parent / ".env",
    ]
    return str(next((p for p in candidates if p.exists()), ""))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=_env_file(), extra="ignore")

    database_url: str = "postgresql+asyncpg://omni:omni@localhost:5432/omni_brain"

    jwt_signing_key: str = "dev-only-signing-key-change-me"
    jwt_expires_minutes: int = 60 * 24 * 7

    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-4-6"
    anthropic_max_tokens: int = 1024
    anthropic_timeout_seconds: float = 30.0

    groq_api_key: str = ""
    openai_api_key: str = ""

    # Fernet key for encrypting integration secrets (API keys, OAuth tokens)
    # at rest. Generate a fresh one for production:
    #   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    integrations_secret_key: str = "dGVzdC1rZXktMzItYnl0ZXMtbG9uZy1hYmNkZWZnaGk="  # dev default; override via env

    agent_max_tool_iterations: int = 6

    # Public base URL the server is reachable at. Used to build OAuth
    # redirect URIs. Set via env in prod (e.g. https://omni-brain.fly.dev).
    public_base_url: str = "http://127.0.0.1:8765"

    # Where the dashboard lives — used to bounce the user back after the
    # OAuth callback completes. Override via env per environment.
    dashboard_base_url: str = "http://localhost:3000"

    log_level: str = "INFO"


settings = Settings()
