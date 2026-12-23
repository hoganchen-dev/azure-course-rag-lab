"""Load and cache runtime configuration for LLM providers and PostgreSQL."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[1]


class DatabaseSettings(BaseSettings):
    """PostgreSQL connection settings only."""

    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
        env_ignore_empty=True,
    )

    # PostgreSQL
    postgres_host: str
    postgres_port: int = Field(default=5432, ge=1, le=65535)
    postgres_db: str
    postgres_user: str
    postgres_password: SecretStr


class Settings(DatabaseSettings):
    """Application settings loaded from environment variables and optional .env."""

    # Models
    llm_provider: Literal["openai", "azure"]
    openai_api_key: SecretStr
    openai_chat_model: str
    openai_embedding_model: str = "text-embedding-3-small"
    embedding_dimensions: int = Field(default=1536, gt=0)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Build and cache the Settings instance once per process."""
    return Settings()
