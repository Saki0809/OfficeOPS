"""Stage 3 tests for session_store, tools (schemas/validation/confirmation gate), and prompts."""

import asyncio
from datetime import date
from typing import Any

import pytest
from google.genai import types

from app.backend_client import BackendClient
from app.prompts import build_system_prompt
from app.schemas import Channel, Domain, Language
from app.session_store import SessionStore
from app.tools import (
    TOOL_REGISTRY,
    dispatch_tool,
    get_function_declarations,
    get_gemini_tools,
    validate_tool_call,
)


class _FakeClock:
    def __init__(self, start: float = 100.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class _NoWriteSpyClient(BackendClient):
    """Spy client that fails immediately if any write method is ever called."""

    def __init__(self) -> None:
        super().__init__(use_mock=True)
        self.write_calls: list[str] = []

    async def create_it_ticket(self, **kwargs: Any) -> dict[str, Any]:
        self.write_calls.append("create_it_ticket")
        raise AssertionError("Write tool create_it_ticket must not execute in Stage 3!")

    async def submit_leave_request(self, **kwargs: Any) -> dict[str, Any]:
        self.write_calls.append("submit_leave_request")
        raise AssertionError("Write tool submit_leave_request must not execute in Stage 3!")

    async def create_asset_request(self, **kwargs: Any) -> dict[str, Any]:
        self.write_calls.append("create_asset_request")
        raise AssertionError("Write tool create_asset_request must not execute in Stage 3!")

    async def create_inventory_request(self, **kwargs: Any) -> dict[str, Any]:
        self.write_calls.append("create_inventory_request")
        raise AssertionError("Write tool create_inventory_request must not execute in Stage 3!")


# ---------------------------------------------------------------------------
# session_store.py tests
# ---------------------------------------------------------------------------


def test_session_isolation_by_employee_and_session_id() -> None:
    store = SessionStore(max_history=10, ttl_minutes=30, clock=_FakeClock())

    store.append_turn("EMP001", "shared-sess", "user", "My laptop WiFi is down", domain=Domain.IT_SUPPORT)
    store.append_turn("EMP002", "shared-sess", "user", "How many leaves left?", domain=Domain.HR)
    store.set_pending_action(
        "EMP001",
        "shared-sess",
        tool="create_it_ticket",
        domain=Domain.IT_SUPPORT,
        arguments={"issue": "WiFi down"},
        summary="Create IT ticket",
    )

    h1 = store.get_history("EMP001", "shared-sess")
    h2 = store.get_history("EMP002", "shared-sess")
    assert [t.content for t in h1] == ["My laptop WiFi is down"]
    assert [t.content for t in h2] == ["How many leaves left?"]
    assert store.get_pending_action("EMP001", "shared-sess") is not None
    assert store.get_pending_action("EMP002", "shared-sess") is None

    # Mutating returned history list must not alter internal store.
    h1.clear()
    assert len(store.get_history("EMP001", "shared-sess")) == 1


def test_session_history_sliding_window_limit() -> None:
    store = SessionStore(max_history=4, ttl_minutes=30, clock=_FakeClock())
    for i in range(6):
        role = "user" if i % 2 == 0 else "model"
        store.append_turn("EMP001", "s1", role, f"msg-{i}")  # type: ignore[arg-type]

    history = store.get_history("EMP001", "s1")
    assert [t.content for t in history] == ["msg-2", "msg-3", "msg-4", "msg-5"]


def test_session_ttl_expiry_and_cleanup() -> None:
    clock = _FakeClock(start=0.0)
    store = SessionStore(max_history=10, ttl_minutes=5, clock=clock)

    store.append_turn("EMP001", "s1", "user", "hello")
    store.set_pending_action(
        "EMP001",
        "s1",
        tool="create_it_ticket",
        domain=Domain.IT_SUPPORT,
        arguments={"issue": "VPN issue"},
        summary="Create IT ticket",
    )
    assert store.active_session_count() == 1

    # Advance past session TTL (5 min = 300s).
    clock.advance(301.0)
    assert store.get("EMP001", "s1") is None
    assert store.get_history("EMP001", "s1") == []
    assert store.get_pending_action("EMP001", "s1") is None
    assert store.active_session_count() == 0

    # Reusing the same session ID starts completely fresh.
    store.append_turn("EMP001", "s1", "user", "new session")
    assert [t.content for t in store.get_history("EMP001", "s1")] == ["new session"]


def test_stale_pending_action_expires_even_within_live_session() -> None:
    clock = _FakeClock(start=10.0)
    store = SessionStore(
        max_history=10,
        ttl_minutes=60,
        pending_ttl_seconds=120.0,
        clock=clock,
    )

    store.append_turn("EMP001", "s1", "user", "Need a mouse")
    pending = store.set_pending_action(
        "EMP001",
        "s1",
        tool="create_inventory_request",
        domain=Domain.INVENTORY,
        arguments={"item_name": "mouse", "quantity": 1},
        summary="Request 1x mouse",
    )
    assert pending.idempotency_key

    # Still live at +60s.
    clock.advance(60.0)
    assert store.get_pending_action("EMP001", "s1") is not None

    # Stale at +125s while conversation history remains alive.
    clock.advance(65.0)
    assert store.get_pending_action("EMP001", "s1") is None
    assert store.pop_pending_action("EMP001", "s1") is None
    assert [t.content for t in store.get_history("EMP001", "s1")] == ["Need a mouse"]


def test_pop_pending_action_is_atomic_and_prevents_double_use() -> None:
    store = SessionStore(clock=_FakeClock())
    store.set_pending_action(
        "EMP001",
        "s1",
        tool="submit_leave_request",
        domain=Domain.HR,
        arguments={"leave_type": "casual", "start_date": "2027-01-05", "end_date": "2027-01-05"},
        summary="Submit casual leave",
    )
    first = store.pop_pending_action("EMP001", "s1")
    second = store.pop_pending_action("EMP001", "s1")
    assert first is not None
    assert second is None


def test_session_store_validates_inputs() -> None:
    store = SessionStore(clock=_FakeClock())
    with pytest.raises(ValueError):
        store.append_turn("   ", "s1", "user", "hello")
    with pytest.raises(ValueError):
        store.append_turn("EMP001", "", "user", "hello")
    with pytest.raises(ValueError):
        store.append_turn("EMP001", "s1", "system", "bad role")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        store.append_turn("EMP001", "s1", "user", "   ")


# ---------------------------------------------------------------------------
# tools.py tests
# ---------------------------------------------------------------------------


def test_gemini_tool_declarations_cover_all_four_domains() -> None:
    tools = get_gemini_tools()
    assert len(tools) == 1
    assert isinstance(tools[0], types.Tool)

    declarations = get_function_declarations()
    assert len(declarations) == 10
    names = {d.name for d in declarations}
    assert names == {
        "create_it_ticket",
        "get_it_tickets",
        "find_past_solutions",
        "get_leave_balance",
        "submit_leave_request",
        "get_hr_policy",
        "get_employee_assets",
        "create_asset_request",
        "check_inventory_stock",
        "create_inventory_request",
    }

    domains_covered = {spec.domain for spec in TOOL_REGISTRY.values()}
    assert domains_covered == {
        Domain.IT_SUPPORT,
        Domain.HR,
        Domain.ASSET_MANAGEMENT,
        Domain.INVENTORY,
    }

    # Verify employee_id is NEVER exposed to the LLM and every write requires confirmation.
    for decl in declarations:
        assert decl.description and len(decl.description) > 20
        props = (decl.parameters_json_schema or {}).get("properties", {})
        assert "employee_id" not in props

    write_specs = [spec for spec in TOOL_REGISTRY.values() if spec.is_write]
    assert len(write_specs) == 4
    assert all(spec.requires_confirmation is True for spec in write_specs)


def test_tool_argument_validation_rejects_invalid_and_spoofed_inputs() -> None:
    # Unknown tool
    spec, _, err = validate_tool_call("drop_database", {})
    assert spec is None
    assert err is not None

    # Non-dict args
    _, _, err = validate_tool_call("get_hr_policy", "leave")  # type: ignore[arg-type]
    assert err is not None

    # Spoofed employee_id rejected by extra="forbid"
    _, _, err = validate_tool_call("get_leave_balance", {"employee_id": "EMP999"})
    assert err is not None
    assert "employee_id" in err

    # Invalid calendar date
    _, _, err = validate_tool_call(
        "submit_leave_request",
        {"leave_type": "casual", "start_date": "2027-02-30", "end_date": "2027-03-01"},
    )
    assert err is not None

    # end_date earlier than start_date
    _, _, err = validate_tool_call(
        "submit_leave_request",
        {"leave_type": "sick", "start_date": "2027-01-10", "end_date": "2027-01-05"},
    )
    assert err is not None

    # Bad leave type enum
    _, _, err = validate_tool_call(
        "submit_leave_request",
        {"leave_type": "vacation", "start_date": "2027-01-05", "end_date": "2027-01-06"},
    )
    assert err is not None

    # Boolean quantity and zero quantity rejected
    _, _, err_bool = validate_tool_call(
        "create_inventory_request", {"item_name": "mouse", "quantity": True}
    )
    _, _, err_zero = validate_tool_call(
        "create_inventory_request", {"item_name": "mouse", "quantity": 0}
    )
    _, _, err_high = validate_tool_call(
        "create_inventory_request", {"item_name": "mouse", "quantity": 500}
    )
    assert err_bool is not None
    assert err_zero is not None
    assert err_high is not None


def test_python_confirmation_gate_blocks_all_unconfirmed_writes() -> None:
    write_cases = [
        ("create_it_ticket", {"issue": "VPN won't connect", "category": "network", "priority": "high"}),
        ("submit_leave_request", {"leave_type": "casual", "start_date": "2027-01-05", "end_date": "2027-01-06"}),
        ("create_asset_request", {"asset_type": "laptop", "request_type": "replacement", "reason": "broken hinge"}),
        ("create_inventory_request", {"item_name": "mouse", "quantity": 2}),
    ]

    async def run() -> None:
        spy = _NoWriteSpyClient()
        for tool_name, args in write_cases:
            res = await dispatch_tool(
                tool_name,
                args,
                employee_id="EMP001",
                backend_client=spy,
                confirmed=False,
            )
            assert res["ok"] is False
            assert res["status"] == "confirmation_required"
            assert res["data"]["tool"] == tool_name
            assert res["data"]["summary"]
        assert spy.write_calls == []

    asyncio.run(run())


def test_read_tools_dispatch_to_backend_client() -> None:
    async def run() -> None:
        client = BackendClient(use_mock=True)

        tickets = await dispatch_tool("get_it_tickets", {}, employee_id="EMP001", backend_client=client)
        assert tickets["ok"] is True
        assert len(tickets["data"]["tickets"]) == 1

        balance = await dispatch_tool("get_leave_balance", {}, employee_id="EMP001", backend_client=client)
        assert balance["ok"] is True
        assert balance["data"]["balances"]["casual"] == 8

        policy = await dispatch_tool("get_hr_policy", {"topic": "wfh"}, employee_id="EMP001", backend_client=client)
        assert policy["ok"] is True

        assets = await dispatch_tool("get_employee_assets", {}, employee_id="EMP001", backend_client=client)
        assert assets["ok"] is True
        assert len(assets["data"]["assets"]) == 2

        stock = await dispatch_tool("check_inventory_stock", {"item_name": "mouse"}, employee_id="EMP001", backend_client=client)
        assert stock["ok"] is True
        assert stock["data"]["available"] == 14

    asyncio.run(run())


# ---------------------------------------------------------------------------
# prompts.py tests
# ---------------------------------------------------------------------------


def test_system_prompt_multilingual_grounded_and_complete() -> None:
    prompt_auto = build_system_prompt(
        language=Language.AUTO,
        channel=Channel.VOICE,
        employee_id="EMP001",
        current_date=date(2026, 12, 29),
    )
    assert "2026-12-29" in prompt_auto
    assert "EMP001" in prompt_auto
    assert "English" in prompt_auto and "Telugu" in prompt_auto and "Tenglish" in prompt_auto
    assert "VOICE channel" in prompt_auto

    for domain_name in ("it_support", "hr", "asset_management", "inventory"):
        assert domain_name in prompt_auto

    for tool_name in TOOL_REGISTRY:
        assert tool_name in prompt_auto

    # Grounding & truthfulness directives
    assert "Never invent or guess" in prompt_auto
    assert "Never claim a write operation succeeded" in prompt_auto
    assert "clarifying question" in prompt_auto

    prompt_te = build_system_prompt(language=Language.TE, channel=Channel.WEB)
    assert "తెలుగు" in prompt_te
    prompt_tenglish = build_system_prompt(language=Language.TENGLISH, channel=Channel.SLACK)
    assert "Tenglish" in prompt_tenglish
    assert "Avoid Telugu script" in prompt_tenglish
