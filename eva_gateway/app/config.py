"""Configuration for the isolated Sarvam EVA -> Gemini Supervisor gateway."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_ENV_FILE),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "OfficeOps EVA Integration Gateway"
    app_env: str = "development"
    app_version: str = "1.0.0"

    # Dedicated random integration secret validated via X-OfficeOps-Token.
    # NEVER reuse GEMINI_API_KEY or SARVAM_API_KEY here.
    eva_gateway_token: str = Field(default="")

    # Internal Gemini Supervisor endpoint (never exposed publicly through this gateway)
    supervisor_chat_url: str = Field(default="http://127.0.0.1:8001/api/agent/chat")
    supervisor_timeout_seconds: float = Field(default=45.0, gt=0, le=120)

    # Explicit hackathon allowlist of fictional demo employee IDs (comma-separated in .env).
    # In production, bind employee identity to a verified authenticated session instead.
    allowed_employee_ids: str = Field(
        default="EMP-101,EMP001,EMP-102,EMP-103,EMP-104,EMP-105,EMP-106,EMP002"
    )

    # Per-client sliding-window rate limit (requests per 60 seconds)
    rate_limit_per_minute: int = Field(default=30, ge=1, le=600)

    @property
    def allowlist_set(self) -> set[str]:
        return {
            item.strip().upper()
            for item in (self.allowed_employee_ids or "").split(",")
            if item.strip()
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
