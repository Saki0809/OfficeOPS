"""Gemini-compatible tool declarations, strict validation, and BackendClient dispatch.

Security & safety guarantees enforced in Python (not just the prompt):
1. `employee_id` is NEVER exposed as a Gemini-controlled tool argument; the
   dispatcher injects the verified request `employee_id` on every call.
2. Every tool validates arguments against a strict Pydantic v2 schema
   (`extra="forbid"`) before invoking `BackendClient`.
3. Every write tool has `requires_confirmation=True` and is BLOCKED from calling
   `BackendClient` unless `confirmed=True` is explicitly passed.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date
from enum import Enum
from typing import Any

from google.genai import types
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from app.backend_client import BackendClient
from app.schemas import Domain


# ---------------------------------------------------------------------------
# Controlled enums for unambiguous tool schemas
# ---------------------------------------------------------------------------


class TicketCategory(str, Enum):
    HARDWARE = "hardware"
    SOFTWARE = "software"
    NETWORK = "network"
    ACCESS = "access"
    EMAIL = "email"
    PRINTER = "printer"
    GENERAL = "general"


class TicketPriority(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


class LeaveType(str, Enum):
    CASUAL = "casual"
    SICK = "sick"
    EARNED = "earned"


class AssetRequestType(str, Enum):
    NEW = "new"
    REPLACEMENT = "replacement"
    RETURN = "return"


# ---------------------------------------------------------------------------
# Strict Pydantic argument models (single source of truth for schema & validation)
# ---------------------------------------------------------------------------


class _ToolArgsBase(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class CreateItTicketArgs(_ToolArgsBase):
    issue: str = Field(
        ...,
        min_length=3,
        max_length=500,
        description="Clear description of the employee's technical problem.",
    )
    category: TicketCategory = Field(
        default=TicketCategory.GENERAL,
        description="Issue category.",
    )
    priority: TicketPriority = Field(
        default=TicketPriority.MEDIUM,
        description="Urgency level: low, medium, high, or urgent.",
    )


class GetItTicketsArgs(_ToolArgsBase):
    ticket_id: str | None = Field(
        default=None,
        min_length=2,
        max_length=40,
        description="Specific IT ticket ID (for example IT-1001). Omit to list all tickets for the employee.",
    )


class FindPastSolutionsArgs(_ToolArgsBase):
    query: str = Field(
        ...,
        min_length=2,
        max_length=300,
        description="Keywords describing the employee's technical or project issue (for example 'docker slow laptop', 'vpn disconnects').",
    )


class GetLeaveBalanceArgs(_ToolArgsBase):
    """No employee-supplied arguments required; employee_id is injected server-side."""


class SubmitLeaveRequestArgs(_ToolArgsBase):
    leave_type: LeaveType = Field(
        ...,
        description="Type of leave requested: casual, sick, or earned.",
    )
    start_date: str = Field(
        ...,
        pattern=r"^\d{4}-\d{2}-\d{2}$",
        description="Leave start date in ISO format YYYY-MM-DD.",
    )
    end_date: str = Field(
        ...,
        pattern=r"^\d{4}-\d{2}-\d{2}$",
        description="Leave end date in ISO format YYYY-MM-DD (must be on or after start_date).",
    )
    reason: str = Field(
        default="",
        max_length=300,
        description="Brief reason for the leave request.",
    )

    @field_validator("start_date", "end_date")
    @classmethod
    def _validate_calendar_date(cls, value: str) -> str:
        try:
            date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError(f"'{value}' is not a valid calendar date (YYYY-MM-DD).") from exc
        return value

    @model_validator(mode="after")
    def _validate_date_order(self) -> "SubmitLeaveRequestArgs":
        if date.fromisoformat(self.end_date) < date.fromisoformat(self.start_date):
            raise ValueError("end_date cannot be earlier than start_date.")
        return self


class GetHrPolicyArgs(_ToolArgsBase):
    topic: str = Field(
        ...,
        min_length=2,
        max_length=60,
        description="HR policy topic keyword such as leave, wfh, or reimbursement.",
    )


class GetEmployeeAssetsArgs(_ToolArgsBase):
    """No employee-supplied arguments required; employee_id is injected server-side."""


class CreateAssetRequestArgs(_ToolArgsBase):
    asset_type: str = Field(
        ...,
        min_length=2,
        max_length=60,
        description="Type of company asset (for example laptop, monitor, phone, docking station).",
    )
    request_type: AssetRequestType = Field(
        default=AssetRequestType.NEW,
        description="Whether the employee needs a new asset, a replacement, or a return.",
    )
    reason: str = Field(
        default="",
        max_length=300,
        description="Reason for the asset request.",
    )


class CheckInventoryStockArgs(_ToolArgsBase):
    item_name: str = Field(
        ...,
        min_length=2,
        max_length=80,
        description="Name of the office supply or inventory item (for example mouse, keyboard, headset, notebook, charger).",
    )


class CreateInventoryRequestArgs(_ToolArgsBase):
    item_name: str = Field(
        ...,
        min_length=2,
        max_length=80,
        description="Name of the office supply or inventory item to request.",
    )
    quantity: int = Field(
        ...,
        ge=1,
        le=100,
        description="Positive whole number of units requested (1 to 100).",
    )
    reason: str = Field(
        default="",
        max_length=300,
        description="Optional reason for the supply request.",
    )

    @field_validator("quantity", mode="before")
    @classmethod
    def _reject_bool_quantity(cls, value: Any) -> Any:
        if isinstance(value, bool):
            raise ValueError("quantity must be an integer, not a boolean.")
        return value


# ---------------------------------------------------------------------------
# Explicit tool registry mapping every tool -> BackendClient method
# ---------------------------------------------------------------------------

ToolHandler = Callable[[BackendClient, str, BaseModel, str | None], Awaitable[dict[str, Any]]]


@dataclass(frozen=True)
class ToolSpec:
    """Metadata, schema, safety flag, and backend handler for one tool."""

    name: str
    domain: Domain
    description: str
    args_model: type[BaseModel]
    is_write: bool
    requires_confirmation: bool
    handler: ToolHandler
    summary_builder: Callable[[BaseModel], str]

    def to_parameters_json_schema(self) -> dict[str, Any]:
        """Generate a clean JSON Schema dict suitable for Gemini FunctionDeclaration."""
        schema = self.args_model.model_json_schema()
        schema.pop("title", None)
        return schema

    def to_function_declaration(self) -> types.FunctionDeclaration:
        """Build a Gemini SDK FunctionDeclaration for this tool."""
        return types.FunctionDeclaration(
            name=self.name,
            description=self.description,
            parameters_json_schema=self.to_parameters_json_schema(),
        )


def _format_validation_error(exc: ValidationError) -> str:
    parts = []
    for err in exc.errors():
        loc = ".".join(str(x) for x in err.get("loc", ())) or "arguments"
        msg = err.get("msg", "Invalid value")
        parts.append(f"{loc}: {msg}")
    return "; ".join(parts)


async def _handle_create_it_ticket(
    client: BackendClient, employee_id: str, args: BaseModel, idempotency_key: str | None
) -> dict[str, Any]:
    parsed: CreateItTicketArgs = args  # type: ignore[assignment]
    return await client.create_it_ticket(
        employee_id=employee_id,
        issue=parsed.issue,
        category=parsed.category.value,
        priority=parsed.priority.value,
        idempotency_key=idempotency_key,
    )


async def _handle_get_it_tickets(
    client: BackendClient, employee_id: str, args: BaseModel, _: str | None
) -> dict[str, Any]:
    parsed: GetItTicketsArgs = args  # type: ignore[assignment]
    return await client.get_it_tickets(employee_id=employee_id, ticket_id=parsed.ticket_id)


async def _handle_find_past_solutions(
    client: BackendClient, _: str, args: BaseModel, __: str | None
) -> dict[str, Any]:
    parsed: FindPastSolutionsArgs = args  # type: ignore[assignment]
    return await client.search_past_solutions(query=parsed.query)


async def _handle_get_leave_balance(
    client: BackendClient, employee_id: str, _: BaseModel, __: str | None
) -> dict[str, Any]:
    return await client.get_leave_balance(employee_id=employee_id)


async def _handle_submit_leave_request(
    client: BackendClient, employee_id: str, args: BaseModel, idempotency_key: str | None
) -> dict[str, Any]:
    parsed: SubmitLeaveRequestArgs = args  # type: ignore[assignment]
    return await client.submit_leave_request(
        employee_id=employee_id,
        leave_type=parsed.leave_type.value,
        start_date=parsed.start_date,
        end_date=parsed.end_date,
        reason=parsed.reason,
        idempotency_key=idempotency_key,
    )


async def _handle_get_hr_policy(
    client: BackendClient, _: str, args: BaseModel, __: str | None
) -> dict[str, Any]:
    parsed: GetHrPolicyArgs = args  # type: ignore[assignment]
    return await client.get_hr_policy(topic=parsed.topic)


async def _handle_get_employee_assets(
    client: BackendClient, employee_id: str, _: BaseModel, __: str | None
) -> dict[str, Any]:
    return await client.get_employee_assets(employee_id=employee_id)


async def _handle_create_asset_request(
    client: BackendClient, employee_id: str, args: BaseModel, idempotency_key: str | None
) -> dict[str, Any]:
    parsed: CreateAssetRequestArgs = args  # type: ignore[assignment]
    return await client.create_asset_request(
        employee_id=employee_id,
        asset_type=parsed.asset_type,
        request_type=parsed.request_type.value,
        reason=parsed.reason,
        idempotency_key=idempotency_key,
    )


async def _handle_check_inventory_stock(
    client: BackendClient, _: str, args: BaseModel, __: str | None
) -> dict[str, Any]:
    parsed: CheckInventoryStockArgs = args  # type: ignore[assignment]
    return await client.check_inventory_stock(item_name=parsed.item_name)


async def _handle_create_inventory_request(
    client: BackendClient, employee_id: str, args: BaseModel, idempotency_key: str | None
) -> dict[str, Any]:
    parsed: CreateInventoryRequestArgs = args  # type: ignore[assignment]
    return await client.create_inventory_request(
        employee_id=employee_id,
        item_name=parsed.item_name,
        quantity=parsed.quantity,
        reason=parsed.reason,
        idempotency_key=idempotency_key,
    )


_SPECS: tuple[ToolSpec, ...] = (
    # IT Support
    ToolSpec(
        name="create_it_ticket",
        domain=Domain.IT_SUPPORT,
        description=(
            "Create a new IT support ticket for technical problems such as laptop, WiFi, VPN, "
            "email, software, access, or printer issues. WRITE operation: requires confirmation."
        ),
        args_model=CreateItTicketArgs,
        is_write=True,
        requires_confirmation=True,
        handler=_handle_create_it_ticket,
        summary_builder=lambda a: (
            f"Create {a.priority.value}-priority {a.category.value} IT ticket: '{a.issue}'"  # type: ignore[attr-defined]
        ),
    ),
    ToolSpec(
        name="get_it_tickets",
        domain=Domain.IT_SUPPORT,
        description=(
            "List the current employee's IT support tickets, or fetch status of one ticket when "
            "`ticket_id` is provided. READ operation."
        ),
        args_model=GetItTicketsArgs,
        is_write=False,
        requires_confirmation=False,
        handler=_handle_get_it_tickets,
        summary_builder=lambda a: (
            f"Check IT ticket {a.ticket_id}" if a.ticket_id else "List employee IT tickets"  # type: ignore[attr-defined]
        ),
    ),
    ToolSpec(
        name="find_past_solutions",
        domain=Domain.IT_SUPPORT,
        description=(
            "Search past resolved IT tickets, teammate troubleshooting notes, and company runbooks "
            "for a similar issue so you can ask a clarifying diagnostic question and guide a new "
            "employee through the proven solution before raising a ticket. READ operation."
        ),
        args_model=FindPastSolutionsArgs,
        is_write=False,
        requires_confirmation=False,
        handler=_handle_find_past_solutions,
        summary_builder=lambda a: f"Search past solutions for '{a.query}'",  # type: ignore[attr-defined]
    ),
    # HR
    ToolSpec(
        name="get_leave_balance",
        domain=Domain.HR,
        description=(
            "Fetch the current employee's remaining casual, sick, and earned leave balances. "
            "READ operation."
        ),
        args_model=GetLeaveBalanceArgs,
        is_write=False,
        requires_confirmation=False,
        handler=_handle_get_leave_balance,
        summary_builder=lambda _: "Check leave balance",
    ),
    ToolSpec(
        name="submit_leave_request",
        domain=Domain.HR,
        description=(
            "Submit a leave request for the current employee. Requires `leave_type` "
            "(casual, sick, earned), `start_date`, and `end_date` in YYYY-MM-DD format. "
            "WRITE operation: requires confirmation."
        ),
        args_model=SubmitLeaveRequestArgs,
        is_write=True,
        requires_confirmation=True,
        handler=_handle_submit_leave_request,
        summary_builder=lambda a: (
            f"Submit {a.leave_type.value} leave from {a.start_date} to {a.end_date}"  # type: ignore[attr-defined]
        ),
    ),
    ToolSpec(
        name="get_hr_policy",
        domain=Domain.HR,
        description=(
            "Look up an official HR policy summary by topic keyword (for example leave, wfh, "
            "reimbursement). READ operation."
        ),
        args_model=GetHrPolicyArgs,
        is_write=False,
        requires_confirmation=False,
        handler=_handle_get_hr_policy,
        summary_builder=lambda a: f"Look up HR policy for '{a.topic}'",  # type: ignore[attr-defined]
    ),
    # Asset Management
    ToolSpec(
        name="get_employee_assets",
        domain=Domain.ASSET_MANAGEMENT,
        description=(
            "List company assets (such as laptop or monitor) currently assigned to the employee. "
            "READ operation."
        ),
        args_model=GetEmployeeAssetsArgs,
        is_write=False,
        requires_confirmation=False,
        handler=_handle_get_employee_assets,
        summary_builder=lambda _: "List assigned company assets",
    ),
    ToolSpec(
        name="create_asset_request",
        domain=Domain.ASSET_MANAGEMENT,
        description=(
            "Submit a request for a `new`, `replacement`, or `return` company asset. "
            "WRITE operation: requires confirmation."
        ),
        args_model=CreateAssetRequestArgs,
        is_write=True,
        requires_confirmation=True,
        handler=_handle_create_asset_request,
        summary_builder=lambda a: (
            f"Submit {a.request_type.value} asset request for {a.asset_type}"  # type: ignore[attr-defined]
        ),
    ),
    # Inventory
    ToolSpec(
        name="check_inventory_stock",
        domain=Domain.INVENTORY,
        description=(
            "Check available stock quantity for an office supply or accessory item "
            "(for example mouse, keyboard, headset, notebook, charger). READ operation."
        ),
        args_model=CheckInventoryStockArgs,
        is_write=False,
        requires_confirmation=False,
        handler=_handle_check_inventory_stock,
        summary_builder=lambda a: f"Check inventory stock for '{a.item_name}'",  # type: ignore[attr-defined]
    ),
    ToolSpec(
        name="create_inventory_request",
        domain=Domain.INVENTORY,
        description=(
            "Request office supplies or inventory items for the current employee. Requires "
            "`item_name` and a positive integer `quantity`. WRITE operation: requires confirmation."
        ),
        args_model=CreateInventoryRequestArgs,
        is_write=True,
        requires_confirmation=True,
        handler=_handle_create_inventory_request,
        summary_builder=lambda a: (
            f"Request {a.quantity}x {a.item_name} from inventory"  # type: ignore[attr-defined]
        ),
    ),
)

TOOL_REGISTRY: dict[str, ToolSpec] = {spec.name: spec for spec in _SPECS}


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------


def get_function_declarations() -> list[types.FunctionDeclaration]:
    """Return all Gemini FunctionDeclaration objects."""
    return [spec.to_function_declaration() for spec in _SPECS]


def get_gemini_tools() -> list[types.Tool]:
    """Return the Gemini Tool list ready to pass into GenerateContentConfig."""
    return [types.Tool(function_declarations=get_function_declarations())]


def get_tool_spec(tool_name: str) -> ToolSpec | None:
    """Look up a registered ToolSpec by name."""
    return TOOL_REGISTRY.get(tool_name)


def validate_tool_call(
    tool_name: str,
    raw_args: dict[str, Any] | None,
) -> tuple[ToolSpec | None, BaseModel | None, str | None]:
    """Validate a tool name and its arguments before dispatch.

    Returns `(spec, validated_model, error_message)`.
    """
    spec = TOOL_REGISTRY.get(tool_name)
    if spec is None:
        return None, None, f"Unknown tool '{tool_name}'."

    args_dict = raw_args if raw_args is not None else {}
    if not isinstance(args_dict, dict):
        return spec, None, "Tool arguments must be a JSON object."

    try:
        validated = spec.args_model.model_validate(args_dict)
    except ValidationError as exc:
        return spec, None, _format_validation_error(exc)

    return spec, validated, None


def format_action_summary(spec: ToolSpec, validated_args: BaseModel) -> str:
    """Produce a short human-readable summary of a validated tool call."""
    return spec.summary_builder(validated_args)


async def dispatch_tool(
    tool_name: str,
    raw_args: dict[str, Any] | None,
    *,
    employee_id: str,
    backend_client: BackendClient,
    confirmed: bool = False,
    idempotency_key: str | None = None,
) -> dict[str, Any]:
    """Validate and safely dispatch a tool call to `BackendClient`.

    Enforces confirmation in Python: write tools NEVER execute unless
    `confirmed=True` is explicitly provided.
    """
    clean_emp = employee_id.strip()
    if not clean_emp:
        return {
            "ok": False,
            "status": "validation_error",
            "data": None,
            "error": "employee_id is required to execute any tool.",
        }

    spec, validated, error = validate_tool_call(tool_name, raw_args)
    if spec is None:
        return {"ok": False, "status": "unknown_tool", "data": None, "error": error}
    if error is not None or validated is None:
        return {"ok": False, "status": "validation_error", "data": None, "error": error}

    if spec.requires_confirmation and not confirmed:
        return {
            "ok": False,
            "status": "confirmation_required",
            "data": {
                "tool": spec.name,
                "domain": spec.domain.value,
                "arguments": validated.model_dump(mode="json"),
                "summary": format_action_summary(spec, validated),
            },
            "error": "Explicit employee confirmation is required before executing this write operation.",
        }

    return await spec.handler(backend_client, clean_emp, validated, idempotency_key)
