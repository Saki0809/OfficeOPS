"""Pydantic request, response, and domain schemas for the Supervisor Agent."""

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class Language(str, Enum):
    """Supported input/response languages."""

    EN = "en"
    TE = "te"
    TENGLISH = "tenglish"
    AUTO = "auto"


class Channel(str, Enum):
    """Source channel from which the employee request originates."""

    VOICE = "voice"
    WEB = "web"
    SLACK = "slack"
    TEAMS = "teams"
    WHATSAPP = "whatsapp"
    API = "api"


class Domain(str, Enum):
    """Enterprise operations domains handled by the Supervisor Agent."""

    IT_SUPPORT = "it_support"
    HR = "hr"
    ASSET_MANAGEMENT = "asset_management"
    INVENTORY = "inventory"
    GENERAL = "general"


class ActionStatus(str, Enum):
    """Execution status of a tool call against the backend API."""

    CONFIRMED = "confirmed"
    FAILED = "failed"
    PENDING_CONFIRMATION = "pending_confirmation"
    SKIPPED = "skipped"


class ChatRequest(BaseModel):
    """Incoming employee chat/voice transcript payload."""

    model_config = ConfigDict(
        str_strip_whitespace=True,
        json_schema_extra={
            "examples": [
                {
                    "employee_id": "EMP001",
                    "session_id": "sess-1001",
                    "message": "Naa laptop WiFi connect avvatledu, ticket raise cheyyandi.",
                    "language": "tenglish",
                    "channel": "voice",
                },
                {
                    "employee_id": "EMP002",
                    "session_id": "sess-1002",
                    "message": "How many casual leaves do I have left?",
                    "language": "en",
                    "channel": "web",
                },
            ]
        },
    )

    employee_id: str = Field(
        ...,
        min_length=1,
        max_length=64,
        description=(
            "Unique employee identifier. NOTE: Not authentication — in production, "
            "derive trusted employee identity from verified auth tokens server-side."
        ),
    )
    session_id: str = Field(
        ...,
        min_length=1,
        max_length=128,
        description="Conversation session identifier used to maintain context.",
    )
    message: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="Employee message or voice transcript in English, Telugu, or Tenglish.",
    )
    language: Language = Field(
        default=Language.AUTO,
        description="Preferred language hint (`en`, `te`, `tenglish`, or `auto`).",
    )
    channel: Channel = Field(
        default=Channel.VOICE,
        description="Originating channel (`voice`, `web`, `slack`, `teams`, `whatsapp`, `api`).",
    )


class AgentAction(BaseModel):
    """Record of a tool action proposed or executed via the backend API."""

    tool: str = Field(..., description="Backend tool/function name.")
    arguments: dict[str, Any] = Field(
        default_factory=dict,
        description="Arguments passed (or proposed) for the tool call.",
    )
    status: ActionStatus = Field(
        ...,
        description="Actual execution status reported by the backend or confirmation gate.",
    )
    result: dict[str, Any] | None = Field(
        default=None,
        description="Structured backend response payload when available.",
    )
    error: str | None = Field(
        default=None,
        description="Error message when the backend call failed.",
    )


class ChatResponse(BaseModel):
    """Structured response returned by POST /api/agent/chat."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "session_id": "sess-1001",
                    "reply": "I received your request and will route it once the agent is enabled.",
                    "domain": "general",
                    "language": "tenglish",
                    "actions": [],
                    "requires_confirmation": False,
                }
            ]
        }
    )

    session_id: str = Field(..., description="Echoed conversation session identifier.")
    reply: str = Field(..., description="Assistant reply to speak or display to the employee.")
    domain: Domain = Field(
        default=Domain.GENERAL,
        description="Identified operations domain for the request.",
    )
    language: Language = Field(
        default=Language.AUTO,
        description="Detected or requested response language.",
    )
    actions: list[AgentAction] = Field(
        default_factory=list,
        description="Tool actions proposed or confirmed by the backend.",
    )
    requires_confirmation: bool = Field(
        default=False,
        description="True when the agent needs explicit employee confirmation before executing a write action.",
    )


class HealthResponse(BaseModel):
    """Service health check payload."""

    status: Literal["ok"] = "ok"
    service: str
    version: str
    environment: str
    use_mock_backend: bool
    gemini_configured: bool


class ErrorResponse(BaseModel):
    """Standardized JSON error payload."""

    error: str = Field(..., description="Short machine-friendly error label.")
    detail: str | list[dict[str, Any]] | None = Field(
        default=None,
        description="Human-readable detail or validation error list.",
    )
