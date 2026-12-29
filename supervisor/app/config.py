"""Application configuration loaded from environment variables and .env."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the Supervisor Agent service."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = Field(default="OfficeOps AI Supervisor Agent")
    app_env: str = Field(default="development")
    app_version: str = Field(default="0.1.0")
    debug: bool = Field(default=False)
    cors_origins: list[str] = Field(default_factory=lambda: ["*"])

    # Gemini reasoning model
    gemini_api_key: str | None = Field(default=None)
    gemini_model: str = Field(default="gemini-3.5-flash-lite")

    # Teammate's FastAPI backend (all DB operations go through this API)
    backend_base_url: str = Field(default="http://127.0.0.1:8000")
    backend_timeout_seconds: float = Field(default=10.0, gt=0)
    use_mock_backend: bool = Field(default=True)

    # In-memory session store
    session_max_history: int = Field(default=20, ge=2, le=100)
    session_ttl_minutes: int = Field(default=60, ge=1, le=1440)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
