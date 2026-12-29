from typing import Any, Literal
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str
    full_name: str | None = None
    department_id: str | None = None
    designation: str | None = None


class ProfileUpdateRequest(BaseModel):
    preferred_language: Literal["en-IN", "te-IN", "tenglish", "auto"] | None = None
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    avatar_initials: str | None = Field(default=None, min_length=1, max_length=3)
    phone: str | None = Field(default=None, max_length=40)
    location: str | None = Field(default=None, max_length=120)


class TicketCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    description: str = Field(..., min_length=3, max_length=2000)
    category: Literal[
        "laptop_boot", "slow_performance", "network", "peripherals",
        "monitor", "software_install", "app_crash", "hardware_replacement", "other"
    ] = "other"
    priority: Literal["low", "medium", "high", "critical"] = "medium"
    device_id: str | None = None
    source: str = "web"
    idempotency_key: str | None = None


class TicketUpdateRequest(BaseModel):
    status: Literal["open", "assigned", "in_progress", "waiting_for_employee", "resolved", "closed"] | None = None
    priority: Literal["low", "medium", "high", "critical"] | None = None
    resolution_notes: str | None = None
    comment: str | None = None
    is_internal: bool = False


class AssetCreateRequest(BaseModel):
    asset_tag: str
    name: str
    category: Literal["laptop", "desktop", "monitor", "keyboard", "mouse", "ethernet_cable", "charger", "headset", "accessory"]
    brand: str | None = None
    model: str | None = None
    serial_number: str | None = None
    specs: str | None = None
    notes: str | None = None


class AssetUpdateRequest(BaseModel):
    status: Literal["available", "assigned", "under_maintenance", "damaged", "retired"] | None = None
    notes: str | None = None
    name: str | None = None


class AssetAllocateRequest(BaseModel):
    asset_id: str
    employee_id: str | None = None
    notes: str = ""


class AssetReturnRequest(BaseModel):
    asset_id: str
    notes: str = ""


class InventoryUpdateRequest(BaseModel):
    quantity: int = Field(..., ge=0)
    min_stock_level: int | None = Field(default=None, ge=0)


class PurchaseRequestCreate(BaseModel):
    item_name: str
    category: str = "laptop"
    quantity: int = Field(..., gt=0)
    reason: str
    estimated_cost_inr: float = Field(default=0, ge=0)
    inventory_item_id: str | None = None


class EmployeeCreateRequest(BaseModel):
    full_name: str
    email: str
    department_id: str | None = None
    designation: str
    joining_date: str | None = None
    phone: str | None = None
    location: str = "Hyderabad HQ"


class OnboardingCreateRequest(BaseModel):
    count: int = Field(default=1, ge=1, le=25)
    role_title: str = "Software Developer"
    department_name: str = "Engineering"
    joining_date: str | None = None
    candidate_names: list[str] | None = None
    software_list: list[str] | None = None
    notes: str = ""


class OnboardingTaskUpdateRequest(BaseModel):
    status: Literal["pending", "in_progress", "completed", "blocked"]
    notes: str | None = None


class SoftwareAccessCreateRequest(BaseModel):
    software_name: str
    access_level: str = "standard"
    justification: str = ""
    onboarding_id: str | None = None


class HeartbeatRequest(BaseModel):
    device_identifier: str = Field(..., min_length=2, max_length=120)
    hostname: str = Field(..., min_length=1, max_length=120)
    cpu_percent: float = Field(..., ge=0, le=100)
    ram_percent: float = Field(..., ge=0, le=100)
    disk_percent: float = Field(..., ge=0, le=100)
    available_memory_gb: float | None = Field(default=0, ge=0)
    network_connected: bool = True
    os_info: str | None = None
    assigned_employee_email: str | None = None
    timestamp: str | None = None


class KnowledgeCreateRequest(BaseModel):
    title: str
    category: Literal[
        "it_policy", "troubleshooting", "asset_policy", "software_access",
        "hr_policy", "onboarding", "department", "faq", "approval_rules"
    ]
    content: str
    tags: list[str] = Field(default_factory=list)


class KnowledgeSearchRequest(BaseModel):
    query: str
    category: str | None = None


class ApprovalDecisionRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    notes: str = ""


class AgentChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    conversation_id: str | None = None
    language: Literal["en-IN", "te-IN", "tenglish", "auto"] = "auto"
    confirm_action: bool = False
    pending_action_id: str | None = None
    include_tts: bool = True


class SpeakRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=2400)
    language_code: str = "en-IN"
    speaker: str | None = None
    pace: float = Field(default=1.0, ge=0.5, le=2.0)


class AuthUser(BaseModel):
    profile_id: str
    employee_id: str
    email: str
    full_name: str
    role: Literal["employee", "technician", "hr", "admin"]
    department_id: str | None = None
    department_name: str | None = None
    preferred_language: str = "auto"
    avatar_initials: str = "OP"
    extra: dict[str, Any] = Field(default_factory=dict)
