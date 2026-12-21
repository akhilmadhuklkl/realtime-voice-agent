"""Server-only application settings."""

from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Environment-backed settings. Secrets are never serialized to clients."""

    model_config = SettingsConfigDict(
        env_file=REPOSITORY_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_api_key: SecretStr | None = None
    gemini_live_model: str = "gemini-4-live"
    database_url: str = "postgresql+psycopg://voice_agent:local_voice_agent_dev_only@localhost:5432/voice_agent"


settings = Settings()
