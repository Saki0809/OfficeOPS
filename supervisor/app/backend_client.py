"""Async HTTP client (with mock mode) for the teammate's FastAPI backend.

All enterprise data access goes through this module. No Supabase imports or
direct database connections are permitted anywhere in the Supervisor Agent.

NOTE: Endpoint paths in `DEFAULT_ENDPOINTS` are placeholder REST contracts.
Replace them here (or pass a custom `BackendEndpoints` instance) once the
teammate shares the finalized backend API paths.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any
from urllib.parse import quote
from uuid import uuid4

import httpx

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class BackendEndpoints:
    """Configurable REST endpoint paths for the teammate's FastAPI backend."""

    # IT Support
    it_tickets: str = "/api/it/tickets"
    it_ticket_detail: str = "/api/it/tickets/{ticket_id}"
    it_solutions: str = "/api/it/solutions"

    # HR
    hr_leave_balance: str = "/api/hr/leaves/balance/{employee_id}"
    hr_leave_requests: str = "/api/hr/leaves"
    hr_policy: str = "/api/hr/policies"

    # Asset Management
    employee_assets: str = "/api/assets/employee/{employee_id}"
    asset_requests: str = "/api/assets/requests"

    # Inventory
    inventory_stock: str = "/api/inventory/stock"
    inventory_requests: str = "/api/inventory/requests"


DEFAULT_ENDPOINTS = BackendEndpoints()


def _result(
    *,
    ok: bool,
    status: str,
    data: dict[str, Any] | list[Any] | None = None,
    error: str | None = None,
) -> dict[str, Any]:
    """Build the standardized `{ok, status, data, error}` response envelope."""
    return {
        "ok": ok,
        "status": status,
        "data": data,
        "error": error,
    }


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _extract_error_message(response: httpx.Response) -> str:
    """Extract a concise human-readable error message from an HTTP error response."""
    try:
        body = response.json()
    except ValueError:
        text = response.text.strip()
        return text[:300] if text else response.reason_phrase or "Request failed"

    if isinstance(body, dict):
        for key in ("detail", "error", "message"):
            val = body.get(key)
            if val:
                return str(val)[:300]
    return response.reason_phrase or "Request failed"


def _default_mock_state() -> dict[str, Any]:
    """Return a fresh, isolated mock dataset for hackathon demos and tests."""
    return {
        "tickets": [
            {
                "ticket_id": "IT-1001",
                "employee_id": "EMP001",
                "issue": "VPN disconnects frequently on macOS",
                "category": "network",
                "priority": "medium",
                "status": "open",
                "created_at": "2026-12-28T09:15:00+00:00",
            }
        ],
        "past_solutions": [
            {
                "ticket_number": "TKT-1001",
                "title": "Laptop sluggish when running Docker builds with multiple IDE windows",
                "category": "slow_performance",
                "resolved_by": "Ravi Kumar",
                "resolution_notes": "Cleared Docker build cache and restarted the background indexing service.",
            }
        ],
        "leave_balances": {
            "EMP001": {"casual": 8, "sick": 6, "earned": 12},
            "EMP002": {"casual": 5, "sick": 7, "earned": 10},
        },
        "leave_requests": [],
        "policies": {
            "leave": {
                "topic": "leave",
                "title": "Leave Policy",
                "summary": (
                    "Employees receive 12 casual, 10 sick, and 15 earned leaves per year. "
                    "Planned leaves of 3+ days require manager approval at least 48 hours ahead."
                ),
            },
            "wfh": {
                "topic": "wfh",
                "title": "Work From Home Policy",
                "summary": (
                    "Hybrid policy allows up to 2 WFH days per week with prior team lead notice."
                ),
            },
            "reimbursement": {
                "topic": "reimbursement",
                "title": "Expense Reimbursement Policy",
                "summary": (
                    "Submit bills within 15 days through the HR portal for approval within 5 business days."
                ),
            },
        },
        "assets": {
            "EMP001": [
                {
                    "asset_id": "AST-501",
                    "asset_type": "laptop",
                    "model": "Dell Latitude 5440",
                    "serial_number": "DL5440-8821",
                    "status": "assigned",
                },
                {
                    "asset_id": "AST-502",
                    "asset_type": "monitor",
                    "model": 'Dell 24" P2422H',
                    "serial_number": "DLM24-3310",
                    "status": "assigned",
                },
            ],
            "EMP002": [
                {
                    "asset_id": "AST-601",
                    "asset_type": "laptop",
                    "model": "MacBook Air M3",
                    "serial_number": "MBA3-4490",
                    "status": "assigned",
                }
            ],
        },
        "asset_requests": [],
        "inventory": {
            "mouse": {"item_name": "wireless mouse", "sku": "INV-MSE-01", "available": 14, "unit": "pcs"},
            "keyboard": {"item_name": "usb keyboard", "sku": "INV-KBD-01", "available": 9, "unit": "pcs"},
            "headset": {"item_name": "noise-cancelling headset", "sku": "INV-HST-01", "available": 4, "unit": "pcs"},
            "notebook": {"item_name": "office notebook", "sku": "INV-NBK-01", "available": 35, "unit": "pcs"},
            "charger": {"item_name": "usb-c 65w charger", "sku": "INV-CHG-01", "available": 0, "unit": "pcs"},
        },
        "inventory_requests": [],
    }


@dataclass
class BackendClient:
    """Async client communicating with the teammate's FastAPI backend API.

    When `use_mock` is True (default during hackathon development), methods
    return deterministic in-memory mock responses without making network calls.
    Write operations accept an `idempotency_key` (auto-generated if omitted) and
    are never automatically retried to prevent duplicate side effects.
    """

    base_url: str | None = None
    timeout_seconds: float | None = None
    use_mock: bool | None = None
    endpoints: BackendEndpoints = field(default_factory=lambda: DEFAULT_ENDPOINTS)
    http_client: httpx.AsyncClient | None = None

    _mock_state: dict[str, Any] = field(default_factory=_default_mock_state, init=False, repr=False)
    _idempotency_cache: dict[str, dict[str, Any]] = field(default_factory=dict, init=False, repr=False)
    _ticket_seq: int = field(default=1002, init=False, repr=False)
    _leave_seq: int = field(default=2001, init=False, repr=False)
    _asset_req_seq: int = field(default=3001, init=False, repr=False)
    _inv_req_seq: int = field(default=4001, init=False, repr=False)

    def __post_init__(self) -> None:
        settings: Settings = get_settings()
        self.base_url = (self.base_url or settings.backend_base_url).rstrip("/")
        self.timeout_seconds = (
            self.timeout_seconds
            if self.timeout_seconds is not None
            else settings.backend_timeout_seconds
        )
        self.use_mock = settings.use_mock_backend if self.use_mock is None else self.use_mock

    # ------------------------------------------------------------------
    # Low-level HTTP transport
    # ------------------------------------------------------------------

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        """Execute a single HTTP request and normalize into `{ok, status, data, error}`.

        Writes are intentionally NOT retried on timeout or error to avoid
        duplicate records if the backend already committed the request.
        """
        url = f"{self.base_url}{path}"
        headers: dict[str, str] = {"Accept": "application/json"}
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key

        try:
            if self.http_client is not None:
                response = await self.http_client.request(
                    method,
                    url,
                    params=params,
                    json=json_body,
                    headers=headers,
                    timeout=self.timeout_seconds,
                )
            else:
                async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                    response = await client.request(
                        method,
                        url,
                        params=params,
                        json=json_body,
                        headers=headers,
                    )
        except httpx.TimeoutException:
            logger.warning("Backend timeout on %s %s after %.1fs", method, path, self.timeout_seconds)
            return _result(
                ok=False,
                status="timeout",
                data=None,
                error=f"Backend request timed out after {self.timeout_seconds}s.",
            )
        except httpx.RequestError as exc:
            logger.warning("Backend connection error on %s %s (%s)", method, path, exc.__class__.__name__)
            return _result(
                ok=False,
                status="connection_error",
                data=None,
                error=f"Could not reach backend API: {exc.__class__.__name__}.",
            )

        if response.status_code >= 400:
            err_msg = _extract_error_message(response)
            status_label = "not_found" if response.status_code == 404 else "http_error"
            return _result(
                ok=False,
                status=status_label,
                data=None,
                error=f"HTTP {response.status_code}: {err_msg}",
            )

        if response.status_code == 204 or not response.content:
            return _result(
                ok=False,
                status="invalid_response",
                data=None,
                error="Backend returned an empty response body with no confirmation payload.",
            )

        try:
            payload = response.json()
        except ValueError:
            return _result(
                ok=False,
                status="invalid_response",
                data=None,
                error="Backend returned invalid JSON.",
            )

        if not isinstance(payload, (dict, list)):
            return _result(
                ok=False,
                status="invalid_response",
                data=None,
                error="Backend returned an unexpected JSON type (expected object or list).",
            )

        # Guard against backends that return HTTP 200 with an application-level failure flag.
        if isinstance(payload, dict) and (
            payload.get("ok") is False or payload.get("success") is False
        ):
            return _result(
                ok=False,
                status="backend_error",
                data=None,
                error=str(payload.get("error") or payload.get("message") or "Operation rejected by backend."),
            )

        return _result(ok=True, status="confirmed", data=payload, error=None)

    def _prepare_write_key(self, idempotency_key: str | None) -> str:
        key = (idempotency_key or "").strip()
        return key or str(uuid4())

    def _mock_cache_lookup(self, key: str) -> dict[str, Any] | None:
        cached = self._idempotency_cache.get(key)
        if cached is not None:
            return _result(
                ok=cached["ok"],
                status=cached["status"],
                data=dict(cached["data"]) if isinstance(cached["data"], dict) else cached["data"],
                error=cached["error"],
            )
        return None

    def _mock_cache_store(self, key: str, result: dict[str, Any]) -> dict[str, Any]:
        self._idempotency_cache[key] = result
        return _result(
            ok=result["ok"],
            status=result["status"],
            data=dict(result["data"]) if isinstance(result["data"], dict) else result["data"],
            error=result["error"],
        )

    # ------------------------------------------------------------------
    # Domain 1: IT Support
    # ------------------------------------------------------------------

    async def create_it_ticket(
        self,
        *,
        employee_id: str,
        issue: str,
        category: str = "general",
        priority: str = "medium",
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        """Create an IT support ticket for an employee."""
        employee_id = employee_id.strip()
        issue = issue.strip()
        if not employee_id or not issue:
            return _result(
                ok=False,
                status="validation_error",
                error="employee_id and issue are required to create an IT ticket.",
            )

        key = self._prepare_write_key(idempotency_key)
        if self.use_mock:
            if (cached := self._mock_cache_lookup(key)) is not None:
                return cached
            ticket = {
                "ticket_id": f"IT-{self._ticket_seq}",
                "employee_id": employee_id,
                "issue": issue,
                "category": category.strip() or "general",
                "priority": priority.strip().lower() or "medium",
                "status": "open",
                "created_at": _utc_now_iso(),
            }
            self._ticket_seq += 1
            self._mock_state["tickets"].append(ticket)
            return self._mock_cache_store(key, _result(ok=True, status="confirmed", data=ticket))

        return await self._request(
            "POST",
            self.endpoints.it_tickets,
            json_body={
                "employee_id": employee_id,
                "issue": issue,
                "category": category.strip() or "general",
                "priority": priority.strip().lower() or "medium",
            },
            idempotency_key=key,
        )

    async def get_it_tickets(
        self,
        *,
        employee_id: str,
        ticket_id: str | None = None,
    ) -> dict[str, Any]:
        """Fetch an employee's IT tickets or a single ticket by ID."""
        employee_id = employee_id.strip()
        if not employee_id:
            return _result(
                ok=False,
                status="validation_error",
                error="employee_id is required to fetch IT tickets.",
            )

        clean_ticket_id = ticket_id.strip() if ticket_id else None
        if self.use_mock:
            if clean_ticket_id:
                for ticket in self._mock_state["tickets"]:
                    if (
                        ticket["ticket_id"].lower() == clean_ticket_id.lower()
                        and ticket["employee_id"] == employee_id
                    ):
                        return _result(ok=True, status="confirmed", data=dict(ticket))
                return _result(
                    ok=False,
                    status="not_found",
                    error=f"Ticket '{clean_ticket_id}' was not found for employee {employee_id}.",
                )
            matching = [
                dict(t) for t in self._mock_state["tickets"] if t["employee_id"] == employee_id
            ]
            return _result(ok=True, status="confirmed", data={"employee_id": employee_id, "tickets": matching})

        if clean_ticket_id:
            path = self.endpoints.it_ticket_detail.format(ticket_id=quote(clean_ticket_id, safe=""))
            return await self._request("GET", path, params={"employee_id": employee_id})

        return await self._request(
            "GET",
            self.endpoints.it_tickets,
            params={"employee_id": employee_id},
        )

    async def search_past_solutions(self, *, query: str) -> dict[str, Any]:
        """Search past resolved tickets, troubleshooting notes, and KB runbooks."""
        clean_query = query.strip()
        if not clean_query:
            return _result(
                ok=False,
                status="validation_error",
                error="query is required to search past solutions.",
            )

        if self.use_mock:
            terms = [t.lower().strip(".,?!;:'\"") for t in clean_query.split() if len(t) > 2]
            matches = []
            for entry in self._mock_state.get("past_solutions", []):
                hay = f"{entry.get('title', '')} {entry.get('category', '')} {entry.get('resolution_notes', '')}".lower()
                if any(term in hay for term in terms) or not terms:
                    matches.append(dict(entry))
            return _result(
                ok=True,
                status="confirmed",
                data={"query": clean_query, "past_tickets": matches, "runbooks": []},
            )

        return await self._request(
            "GET",
            self.endpoints.it_solutions,
            params={"query": clean_query},
        )

    # ------------------------------------------------------------------
    # Domain 2: HR
    # ------------------------------------------------------------------

    async def get_leave_balance(self, *, employee_id: str) -> dict[str, Any]:
        """Fetch the remaining leave balance for an employee."""
        employee_id = employee_id.strip()
        if not employee_id:
            return _result(
                ok=False,
                status="validation_error",
                error="employee_id is required to check leave balance.",
            )

        if self.use_mock:
            balance = self._mock_state["leave_balances"].get(employee_id)
            if balance is None:
                return _result(
                    ok=False,
                    status="not_found",
                    error=f"No leave balance record found for employee {employee_id}.",
                )
            return _result(
                ok=True,
                status="confirmed",
                data={"employee_id": employee_id, "balances": dict(balance)},
            )

        path = self.endpoints.hr_leave_balance.format(employee_id=quote(employee_id, safe=""))
        return await self._request("GET", path)

    async def submit_leave_request(
        self,
        *,
        employee_id: str,
        leave_type: str,
        start_date: str,
        end_date: str,
        reason: str = "",
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        """Submit an employee leave request."""
        employee_id = employee_id.strip()
        leave_type = leave_type.strip().lower()
        start_date = start_date.strip()
        end_date = end_date.strip()
        if not employee_id or not leave_type or not start_date or not end_date:
            return _result(
                ok=False,
                status="validation_error",
                error="employee_id, leave_type, start_date, and end_date are required.",
            )

        try:
            start_dt = date.fromisoformat(start_date)
            end_dt = date.fromisoformat(end_date)
        except ValueError:
            return _result(
                ok=False,
                status="validation_error",
                error="start_date and end_date must be valid ISO dates (YYYY-MM-DD).",
            )
        if end_dt < start_dt:
            return _result(
                ok=False,
                status="validation_error",
                error="end_date cannot be earlier than start_date.",
            )

        key = self._prepare_write_key(idempotency_key)
        if self.use_mock:
            if (cached := self._mock_cache_lookup(key)) is not None:
                return cached
            days = (end_dt - start_dt).days + 1
            record = {
                "request_id": f"LV-{self._leave_seq}",
                "employee_id": employee_id,
                "leave_type": leave_type,
                "start_date": start_date,
                "end_date": end_date,
                "days": days,
                "reason": reason.strip(),
                "status": "pending_approval",
                "created_at": _utc_now_iso(),
            }
            self._leave_seq += 1
            self._mock_state["leave_requests"].append(record)
            return self._mock_cache_store(key, _result(ok=True, status="confirmed", data=record))

        return await self._request(
            "POST",
            self.endpoints.hr_leave_requests,
            json_body={
                "employee_id": employee_id,
                "leave_type": leave_type,
                "start_date": start_date,
                "end_date": end_date,
                "reason": reason.strip(),
            },
            idempotency_key=key,
        )

    async def get_hr_policy(self, *, topic: str) -> dict[str, Any]:
        """Look up an HR policy summary by topic."""
        clean_topic = topic.strip().lower()
        if not clean_topic:
            return _result(
                ok=False,
                status="validation_error",
                error="topic is required to look up an HR policy.",
            )

        if self.use_mock:
            for key, policy in self._mock_state["policies"].items():
                if key in clean_topic or clean_topic in key:
                    return _result(ok=True, status="confirmed", data=dict(policy))
            return _result(
                ok=False,
                status="not_found",
                error=f"No HR policy found for topic '{topic.strip()}'.",
            )

        return await self._request(
            "GET",
            self.endpoints.hr_policy,
            params={"topic": clean_topic},
        )

    # ------------------------------------------------------------------
    # Domain 3: Asset Management
    # ------------------------------------------------------------------

    async def get_employee_assets(self, *, employee_id: str) -> dict[str, Any]:
        """List company assets currently assigned to an employee."""
        employee_id = employee_id.strip()
        if not employee_id:
            return _result(
                ok=False,
                status="validation_error",
                error="employee_id is required to fetch assigned assets.",
            )

        if self.use_mock:
            assets = [dict(a) for a in self._mock_state["assets"].get(employee_id, [])]
            return _result(
                ok=True,
                status="confirmed",
                data={"employee_id": employee_id, "assets": assets},
            )

        path = self.endpoints.employee_assets.format(employee_id=quote(employee_id, safe=""))
        return await self._request("GET", path)

    async def create_asset_request(
        self,
        *,
        employee_id: str,
        asset_type: str,
        request_type: str = "new",
        reason: str = "",
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        """Submit an asset allocation, replacement, or return request."""
        employee_id = employee_id.strip()
        asset_type = asset_type.strip().lower()
        request_type = request_type.strip().lower()
        if not employee_id or not asset_type:
            return _result(
                ok=False,
                status="validation_error",
                error="employee_id and asset_type are required to create an asset request.",
            )
        if request_type not in {"new", "replacement", "return"}:
            return _result(
                ok=False,
                status="validation_error",
                error="request_type must be one of: new, replacement, return.",
            )

        key = self._prepare_write_key(idempotency_key)
        if self.use_mock:
            if (cached := self._mock_cache_lookup(key)) is not None:
                return cached
            record = {
                "request_id": f"AST-REQ-{self._asset_req_seq}",
                "employee_id": employee_id,
                "asset_type": asset_type,
                "request_type": request_type,
                "reason": reason.strip(),
                "status": "submitted",
                "created_at": _utc_now_iso(),
            }
            self._asset_req_seq += 1
            self._mock_state["asset_requests"].append(record)
            return self._mock_cache_store(key, _result(ok=True, status="confirmed", data=record))

        return await self._request(
            "POST",
            self.endpoints.asset_requests,
            json_body={
                "employee_id": employee_id,
                "asset_type": asset_type,
                "request_type": request_type,
                "reason": reason.strip(),
            },
            idempotency_key=key,
        )

    # ------------------------------------------------------------------
    # Domain 4: Inventory
    # ------------------------------------------------------------------

    async def check_inventory_stock(self, *, item_name: str) -> dict[str, Any]:
        """Check available stock for an office supply/inventory item."""
        clean_item = item_name.strip().lower()
        if not clean_item:
            return _result(
                ok=False,
                status="validation_error",
                error="item_name is required to check inventory stock.",
            )

        if self.use_mock:
            for key, item in self._mock_state["inventory"].items():
                if key in clean_item or clean_item in item["item_name"]:
                    return _result(ok=True, status="confirmed", data=dict(item))
            return _result(
                ok=False,
                status="not_found",
                error=f"Inventory item '{item_name.strip()}' was not found.",
            )

        return await self._request(
            "GET",
            self.endpoints.inventory_stock,
            params={"item": clean_item},
        )

    async def create_inventory_request(
        self,
        *,
        employee_id: str,
        item_name: str,
        quantity: int = 1,
        reason: str = "",
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        """Request office supplies or inventory items for an employee."""
        employee_id = employee_id.strip()
        clean_item = item_name.strip().lower()
        if not employee_id or not clean_item:
            return _result(
                ok=False,
                status="validation_error",
                error="employee_id and item_name are required to request inventory.",
            )
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            return _result(
                ok=False,
                status="validation_error",
                error="quantity must be a positive integer.",
            )

        key = self._prepare_write_key(idempotency_key)
        if self.use_mock:
            if (cached := self._mock_cache_lookup(key)) is not None:
                return cached
            stock_item = next(
                (
                    item
                    for k, item in self._mock_state["inventory"].items()
                    if k in clean_item or clean_item in item["item_name"]
                ),
                None,
            )
            if stock_item is None:
                return _result(
                    ok=False,
                    status="not_found",
                    error=f"Inventory item '{item_name.strip()}' was not found.",
                )
            if stock_item["available"] < quantity:
                return _result(
                    ok=False,
                    status="out_of_stock",
                    error=(
                        f"Only {stock_item['available']} {stock_item['unit']} of "
                        f"{stock_item['item_name']} available."
                    ),
                )
            stock_item["available"] -= quantity
            record = {
                "request_id": f"INV-REQ-{self._inv_req_seq}",
                "employee_id": employee_id,
                "item_name": stock_item["item_name"],
                "quantity": quantity,
                "reason": reason.strip(),
                "status": "approved",
                "remaining_stock": stock_item["available"],
                "created_at": _utc_now_iso(),
            }
            self._inv_req_seq += 1
            self._mock_state["inventory_requests"].append(record)
            return self._mock_cache_store(key, _result(ok=True, status="confirmed", data=record))

        return await self._request(
            "POST",
            self.endpoints.inventory_requests,
            json_body={
                "employee_id": employee_id,
                "item_name": clean_item,
                "quantity": quantity,
                "reason": reason.strip(),
            },
            idempotency_key=key,
        )
