"""Configuration from environment variables."""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # LLM
    anthropic_api_key: str = ""
    openai_api_key: str = ""
    claude_model: str = "claude-sonnet-4-20250514"

    # Wiki
    wiki_root: str = "~/OMNI"

    # External API
    omni_api_key: str = ""

    # Server
    log_level: str = "INFO"
    host: str = "127.0.0.1"
    port: int = 8100

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


settings = Settings()
