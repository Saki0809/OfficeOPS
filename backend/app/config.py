import os
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Supabase
    supabase_url: str = ""
    supabase_service_role_key: str = ""
    supabase_anon_key: str = ""

    # Voice & Audio Provider: Sarvam AI (verified against docs.sarvam.ai)
    sarvam_api_key: str = ""
    sarvam_base_url: str = "https://api.sarvam.ai"
    sarvam_stt_model: str = "saaras:v4"
    sarvam_llm_model: str = "sarvam-105b-conversations"
    sarvam_llm_endpoint: str = "/v1/chat/completions"
    sarvam_tts_model: str = "bulbul:v3"
    sarvam_tts_speaker_en: str = "shubh"
    sarvam_tts_speaker_te: str = "priya"

    # Supervisor Brain Provider: Gemini (verified OpenAI-compatible endpoint)
    llm_provider: str = "auto"  # auto | gemini | sarvam | fallback
    gemini_api_key: str = ""
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    gemini_model: str = "gemini-3.5-flash-lite"

    # App settings
    app_env: str = "development"
    frontend_url: str = "http://localhost:5173"
    auth_secret: str = "officeops-dev-secret-change-in-production"
    device_offline_seconds: int = 60
    device_cpu_warning: float = 75.0
    device_cpu_critical: float = 90.0
    device_ram_warning: float = 80.0
    device_ram_critical: float = 90.0
    device_disk_warning: float = 85.0
    device_disk_critical: float = 95.0
    local_db_path: str = os.path.join(os.path.dirname(os.path.dirname(__file__)), "officeops_dev.db")
    max_audio_mb: int = 10
    device_monitor_api_key: str = ""

    @property
    def is_supabase_configured(self) -> bool:
        return bool(self.supabase_url.strip() and self.supabase_service_role_key.strip())

    @property
    def is_sarvam_configured(self) -> bool:
        return bool(self.sarvam_api_key.strip())

    @property
    def is_gemini_configured(self) -> bool:
        return bool(self.gemini_api_key.strip())


@lru_cache()
def get_settings() -> Settings:
    return Settings()
