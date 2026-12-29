"""Strict Pydantic v2 schemas for the EVA -> Supervisor integration gateway."""

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class Language(str, Enum):
    EN = "en"
    TE = "te"
    TENGLISH = "tenglish"
    AUTO = "auto"


class Channel(str, Enum):
    VOICE = "voice"
    WEB = "web"
    API = "api"


class EvaSupervisorRequest(BaseModel):
    """Inbound payload sent by the Sarvam EVA API tool."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    employee_id: str = Field(..., min_length=1, max_length=64)
    session_id: str = Field(..., min_length=1, max_length=128)
    message: str = Field(..., min_length=1, max_length=2000)
    language: Language = Field(default=Language.AUTO)
    channel: Channel = Field(default=Channel.VOICE)


class SupervisorAction(BaseModel):
    tool: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    status: str
    result: dict[str, Any] | None = None
    error: str | None = None


class EvaSupervisorResponse(BaseModel):
    """Exact pass-through response contract from the Gemini Supervisor."""

    session_id: str
    reply: str
    domain: str
    language: str
    actions: list[SupervisorAction] = Field(default_factory=list)
    requires_confirmation: bool = False


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    service: str
    version: str
    token_configured: bool
