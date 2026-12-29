"""Stage 4 end-to-end tests for SupervisorAgent and wired POST /api/agent/chat."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import httpx
from fastapi.testclient import TestClient

from app.agent import (
    GeminiUpstreamError,
    GoogleGenAIResponder,
    SupervisorAgent,
    classify_confirmation,
)
from app.backend_client import BackendClient
from app.config import Settings
from app.main import create_app
from app.schemas import ChatRequest, Domain, Language
from app.session_store import SessionStore


class _FakeClock:
    def __init__(self, start: float = 0.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def _make_text_response(text: str) -> Any:
    return SimpleNamespace(
        candidates=[
            SimpleNamespace(
                content=SimpleNamespace(
                    parts=[SimpleNamespace(text=text, function_call=None)]
                )
            )
        ],
        text=text,
    )


def _make_fc_response(name: str, args: dict[str, Any] | None = None) -> Any:
    fc = SimpleNamespace(name=name, args=args or {})
    return SimpleNamespace(
        candidates=[
            SimpleNamespace(
                content=SimpleNamespace(
                    parts=[SimpleNamespace(text=None, function_call=fc)]
                )
            )
        ],
        text=None,
    )


class _ScriptedGemini:
    """Offline scripted Gemini responder recording every call."""

    def __init__(self, script: list[Any | Callable[[list[Any], Any], Any]]) -> None:
        self._script = list(script)
        self.calls: list[dict[str, Any]] = []

    async def generate(self, *, model: str, contents: list[Any], config: Any) -> Any:
        self.calls.append({"model": model, "contents": list(contents), "config": config})
        if not self._script:
            return _make_text_response("Fallback response")
        step = self._script.pop(0)
        if callable(step):
            return step(contents, config)
        if isinstance(step, Exception):
            raise step
        return step


def _chat(client: TestClient, **kwargs: Any) -> tuple[int, dict[str, Any]]:
    resp = client.post("/api/agent/chat", json=kwargs)
    return resp.status_code, resp.json()


# ---------------------------------------------------------------------------
# Confirmation classifier & configuration tests
# ---------------------------------------------------------------------------


def test_multilingual_confirmation_classifier() -> None:
    for msg in ("yes", "YES!", "ok", "confirm", "yes, confirm", "yes, proceed", "avunu", "cheyyandi.", "అవును", "సరే"):
        assert classify_confirmation(msg) == "confirm", msg

    for msg in ("no", "cancel", "no, cancel", "vaddu", "Cancel cheyyandi!", "వద్దు", "రద్దు"):
        assert classify_confirmation(msg) == "cancel", msg

    for msg in (
        "yes but change quantity to 3",
        "maybe tomorrow",
        "what is my leave balance?",
        "no wait make it sick leave",
    ):
        assert classify_confirmation(msg) == "ambiguous", msg


def test_missing_gemini_api_key_returns_503() -> None:
    agent = SupervisorAgent(
        settings=Settings(gemini_api_key="", use_mock_backend=True),
        gemini_responder=GoogleGenAIResponder(api_key=""),
    )
    client = TestClient(create_app(agent=agent))
    status_code, body = _chat(
        client,
        employee_id="EMP001",
        session_id="s-503",
        message="Check my leave balance",
    )
    assert status_code == 503
    assert body["error"] == "gemini_not_configured"


def test_gemini_upstream_failure_returns_502_without_polluting_history() -> None:
    store = SessionStore()
    gemini = _ScriptedGemini([GeminiUpstreamError("Upstream timeout")])
    agent = SupervisorAgent(
        backend_client=BackendClient(use_mock=True),
        session_store=store,
        gemini_responder=gemini,
    )
    client = TestClient(create_app(agent=agent))

    status_code, body = _chat(
        client,
        employee_id="EMP001",
        session_id="s-502",
        message="Check my assets",
    )
    assert status_code == 502
    assert body["error"] == "gemini_error"
    assert store.get_history("EMP001", "s-502") == []


def test_configurable_gemini_model_is_forwarded() -> None:
    gemini = _ScriptedGemini([_make_text_response("Hello!")])
    agent = SupervisorAgent(
        settings=Settings(gemini_model="gemini-2.5-pro", use_mock_backend=True),
        gemini_responder=gemini,
    )
    client = TestClient(create_app(agent=agent))
    code, body = _chat(client, employee_id="EMP001", session_id="s-model", message="Hi")
    assert code == 200
    assert gemini.calls[0]["model"] == "gemini-2.5-pro"
    assert body["reply"] == "Hello!"


# ---------------------------------------------------------------------------
# End-to-end flows across all 4 domains (read, sequential read->write, confirm)
# ---------------------------------------------------------------------------


def test_e2e_it_support_read_and_write_with_tenglish_confirm() -> None:
    gemini = _ScriptedGemini(
        [
            # Turn 1: read IT tickets
            _make_fc_response("get_it_tickets", {}),
            _make_text_response("Meeru 1 open ticket (IT-1001) kaligi unnaru."),
            # Turn 2: propose write ticket
            _make_fc_response(
                "create_it_ticket",
                {"issue": "Laptop WiFi disconnect avvatledu", "category": "network", "priority": "high"},
            ),
        ]
    )
    backend = BackendClient(use_mock=True)
    agent = SupervisorAgent(backend_client=backend, gemini_responder=gemini)
    client = TestClient(create_app(agent=agent))

    # Turn 1: READ (executes immediately)
    c1, b1 = _chat(
        client,
        employee_id="EMP001",
        session_id="sess-it",
        message="Naa IT tickets status enti?",
        language="auto",
        channel="voice",
    )
    assert c1 == 200
    assert b1["domain"] == "it_support"
    assert b1["language"] == "tenglish"
    assert b1["requires_confirmation"] is False
    assert b1["actions"][0]["tool"] == "get_it_tickets"
    assert b1["actions"][0]["status"] == "confirmed"

    # Turn 2: WRITE proposed -> MUST pause for confirmation
    c2, b2 = _chat(
        client,
        employee_id="EMP001",
        session_id="sess-it",
        message="Naa laptop WiFi disconnect avvatledu, ticket raise cheyyandi",
        language="tenglish",
        channel="voice",
    )
    assert c2 == 200
    assert b2["domain"] == "it_support"
    assert b2["requires_confirmation"] is True
    assert b2["actions"][0]["status"] == "pending_confirmation"
    # Verify nothing written to backend yet!
    assert len(asyncio.run(backend.get_it_tickets(employee_id="EMP001"))["data"]["tickets"]) == 1

    # Turn 3: Confirm in Tenglish -> executes backend write
    c3, b3 = _chat(
        client,
        employee_id="EMP001",
        session_id="sess-it",
        message="avunu cheyyandi",
        language="tenglish",
        channel="voice",
    )
    assert c3 == 200
    assert b3["requires_confirmation"] is False
    assert b3["actions"][0]["status"] == "confirmed"
    ticket_id = b3["actions"][0]["result"]["ticket_id"]
    assert ticket_id in b3["reply"]
    assert len(asyncio.run(backend.get_it_tickets(employee_id="EMP001"))["data"]["tickets"]) == 2


def test_e2e_hr_balance_policy_and_telugu_leave_confirmation() -> None:
    gemini = _ScriptedGemini(
        [
            # Turn 1: sequential read -> get_leave_balance THEN get_hr_policy
            _make_fc_response("get_leave_balance", {}),
            _make_fc_response("get_hr_policy", {"topic": "leave"}),
            _make_text_response("మీకు 8 క్యాజువల్ లీవ్స్ ఉన్నాయి."),
            # Turn 2: propose leave request
            _make_fc_response(
                "submit_leave_request",
                {"leave_type": "casual", "start_date": "2027-01-10", "end_date": "2027-01-11", "reason": "Personal"},
            ),
        ]
    )
    agent = SupervisorAgent(backend_client=BackendClient(use_mock=True), gemini_responder=gemini)
    client = TestClient(create_app(agent=agent))

    c1, b1 = _chat(
        client,
        employee_id="EMP001",
        session_id="sess-hr",
        message="నాకు ఎన్ని లీవ్స్ ఉన్నాయి?",
        language="auto",
        channel="voice",
    )
    assert c1 == 200
    assert b1["domain"] == "hr"
    assert b1["language"] == "te"
    assert [a["tool"] for a in b1["actions"]] == ["get_leave_balance", "get_hr_policy"]
    assert all(a["status"] == "confirmed" for a in b1["actions"])

    c2, b2 = _chat(
        client,
        employee_id="EMP001",
        session_id="sess-hr",
        message="జనవరి 10 నుండి 11 వరకు క్యాజువల్ లీవ్ అప్లై చేయండి",
        language="te",
        channel="voice",
    )
    assert c2 == 200
    assert b2["requires_confirmation"] is True
    assert "దయచేసి నిర్ధారించండి" in b2["reply"]

    c3, b3 = _chat(
        client,
        employee_id="EMP001",
        session_id="sess-hr",
        message="అవును",
        language="te",
        channel="voice",
    )
    assert c3 == 200
    assert b3["requires_confirmation"] is False
    assert b3["actions"][0]["status"] == "confirmed"
    assert b3["actions"][0]["result"]["request_id"] in b3["reply"]


def test_e2e_asset_management_read_and_cancelled_write() -> None:
    gemini = _ScriptedGemini(
        [
            _make_fc_response("get_employee_assets", {}),
            _make_text_response("You have a Dell Latitude 5440 and a Dell 24 monitor."),
            _make_fc_response(
                "create_asset_request",
                {"asset_type": "laptop", "request_type": "replacement", "reason": "Screen flicker"},
            ),
        ]
    )
    backend = BackendClient(use_mock=True)
    agent = SupervisorAgent(backend_client=backend, gemini_responder=gemini)
    client = TestClient(create_app(agent=agent))

    c1, b1 = _chat(client, employee_id="EMP001", session_id="sess-ast", message="What assets do I have?", language="en")
    assert c1 == 200
    assert b1["domain"] == "asset_management"
    assert b1["actions"][0]["status"] == "confirmed"

    c2, b2 = _chat(client, employee_id="EMP001", session_id="sess-ast", message="Replace my laptop", language="en")
    assert c2 == 200
    assert b2["requires_confirmation"] is True

    # Cancel -> skipped, zero backend writes
    c3, b3 = _chat(client, employee_id="EMP001", session_id="sess-ast", message="no cancel", language="en")
    assert c3 == 200
    assert b3["requires_confirmation"] is False
    assert b3["actions"][0]["status"] == "skipped"
    assert backend._mock_state["asset_requests"] == []


def test_e2e_inventory_sequential_check_then_request_ambiguous_then_confirm() -> None:
    gemini = _ScriptedGemini(
        [
            # First check stock, then propose inventory request
            _make_fc_response("check_inventory_stock", {"item_name": "mouse"}),
            _make_fc_response("create_inventory_request", {"item_name": "mouse", "quantity": 2, "reason": "Team"}),
        ]
    )
    backend = BackendClient(use_mock=True)
    agent = SupervisorAgent(backend_client=backend, gemini_responder=gemini)
    client = TestClient(create_app(agent=agent))

    c1, b1 = _chat(client, employee_id="EMP001", session_id="sess-inv", message="Order 2 mice", language="en")
    assert c1 == 200
    assert b1["domain"] == "inventory"
    assert b1["requires_confirmation"] is True
    assert [a["tool"] for a in b1["actions"]] == ["check_inventory_stock", "create_inventory_request"]
    assert [a["status"] for a in b1["actions"]] == ["confirmed", "pending_confirmation"]

    # Ambiguous reply -> stays pending, does NOT execute
    c2, b2 = _chat(client, employee_id="EMP001", session_id="sess-inv", message="yes but maybe 3?", language="en")
    assert c2 == 200
    assert b2["requires_confirmation"] is True
    assert b2["actions"][0]["status"] == "pending_confirmation"
    assert asyncio.run(backend.check_inventory_stock(item_name="mouse"))["data"]["available"] == 14

    # Clear confirm -> executes once
    c3, b3 = _chat(client, employee_id="EMP001", session_id="sess-inv", message="Yes, proceed", language="en")
    assert c3 == 200
    assert b3["requires_confirmation"] is False
    assert b3["actions"][0]["status"] == "confirmed"
    assert b3["actions"][0]["result"]["remaining_stock"] == 12

    # Repeated "yes" after confirmation -> must NOT execute a second time!
    c4, b4 = _chat(client, employee_id="EMP001", session_id="sess-inv", message="yes", language="en")
    assert c4 == 200
    assert b4["actions"] == []
    assert asyncio.run(backend.check_inventory_stock(item_name="mouse"))["data"]["available"] == 12


# ---------------------------------------------------------------------------
# Security, idempotency, expiry, backend failure, loop limit
# ---------------------------------------------------------------------------


def test_idempotency_key_preserved_from_staging_to_http_header() -> None:
    captured_headers: list[str | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path == "/api/it/tickets":
            captured_headers.append(request.headers.get("Idempotency-Key"))
            return httpx.Response(201, json={"ticket_id": "IT-555", "status": "open"})
        return httpx.Response(404, json={"detail": "Not found"})

    async def run() -> None:
        store = SessionStore()
        gemini = _ScriptedGemini(
            [
                _make_fc_response("create_it_ticket", {"issue": "Outlook crash", "category": "email", "priority": "medium"}),
            ]
        )
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
            backend = BackendClient(
                base_url="http://backend.local",
                use_mock=False,
                http_client=http_client,
            )
            agent = SupervisorAgent(backend_client=backend, session_store=store, gemini_responder=gemini)

            r1 = await agent.handle_chat(
                ChatRequest(employee_id="EMP001", session_id="s-idem", message="Outlook crashes", language=Language.EN)
            )
            assert r1.requires_confirmation is True
            staged_key = store.get_pending_action("EMP001", "s-idem").idempotency_key  # type: ignore[union-attr]

            r2 = await agent.handle_chat(
                ChatRequest(employee_id="EMP001", session_id="s-idem", message="confirm", language=Language.EN)
            )
            assert r2.actions[0].status.value == "confirmed"
            assert captured_headers == [staged_key]

    asyncio.run(run())


def test_expired_confirmation_cannot_be_executed() -> None:
    clock = _FakeClock(start=0.0)
    store = SessionStore(ttl_minutes=60, pending_ttl_seconds=30.0, clock=clock)
    backend = BackendClient(use_mock=True)
    gemini = _ScriptedGemini(
        [
            _make_fc_response("create_it_ticket", {"issue": "Monitor flickering"}),
            _make_text_response("There is no pending action to confirm. Please tell me what you need."),
        ]
    )
    agent = SupervisorAgent(backend_client=backend, session_store=store, gemini_responder=gemini)
    client = TestClient(create_app(agent=agent))

    _, b1 = _chat(client, employee_id="EMP001", session_id="s-exp", message="My monitor flickers", language="en")
    assert b1["requires_confirmation"] is True

    # Expire pending confirmation
    clock.advance(45.0)
    _, b2 = _chat(client, employee_id="EMP001", session_id="s-exp", message="yes", language="en")
    assert b2["actions"] == []
    assert len(asyncio.run(backend.get_it_tickets(employee_id="EMP001"))["data"]["tickets"]) == 1


def test_employee_isolation_blocks_cross_employee_confirmation() -> None:
    backend = BackendClient(use_mock=True)
    gemini = _ScriptedGemini(
        [
            _make_fc_response("create_it_ticket", {"issue": "EMP001 laptop issue"}),
            _make_text_response("I don't see any pending request for you."),
        ]
    )
    agent = SupervisorAgent(backend_client=backend, gemini_responder=gemini)
    client = TestClient(create_app(agent=agent))

    # EMP001 stages pending write on shared session ID
    _, b1 = _chat(client, employee_id="EMP001", session_id="shared", message="My laptop broke", language="en")
    assert b1["requires_confirmation"] is True

    # EMP002 sends "yes" on same session ID -> MUST NOT execute EMP001's action!
    _, b2 = _chat(client, employee_id="EMP002", session_id="shared", message="yes", language="en")
    assert b2["actions"] == []
    assert len(asyncio.run(backend.get_it_tickets(employee_id="EMP001"))["data"]["tickets"]) == 1
    assert len(asyncio.run(backend.get_it_tickets(employee_id="EMP002"))["data"]["tickets"]) == 0


def test_backend_failure_on_confirmed_write_never_claims_success() -> None:
    gemini = _ScriptedGemini(
        [
            _make_fc_response("create_inventory_request", {"item_name": "charger", "quantity": 1}),
        ]
    )
    agent = SupervisorAgent(backend_client=BackendClient(use_mock=True), gemini_responder=gemini)
    client = TestClient(create_app(agent=agent))

    _, b1 = _chat(client, employee_id="EMP001", session_id="s-fail", message="Need 1 charger", language="en")
    assert b1["requires_confirmation"] is True

    _, b2 = _chat(client, employee_id="EMP001", session_id="s-fail", message="yes", language="en")
    assert b2["requires_confirmation"] is False
    assert b2["actions"][0]["status"] == "failed"
    assert "Only 0" in (b2["actions"][0]["error"] or "")
    assert "Confirmed!" not in b2["reply"]
    assert "could not complete" in b2["reply"].lower()


def test_spoofed_employee_id_rejected_and_loop_limit_enforced() -> None:
    gemini = _ScriptedGemini(
        [
            _make_fc_response("get_leave_balance", {"employee_id": "EMP999"}),
            _make_fc_response("get_leave_balance", {"employee_id": "EMP999"}),
        ]
    )
    agent = SupervisorAgent(
        backend_client=BackendClient(use_mock=True),
        gemini_responder=gemini,
        max_tool_steps=2,
    )
    client = TestClient(create_app(agent=agent))

    code, body = _chat(client, employee_id="EMP001", session_id="s-loop", message="Check EMP999 leaves", language="en")
    assert code == 200
    assert body["domain"] == Domain.HR.value
    assert len(body["actions"]) == 2
    assert all(a["status"] == "failed" for a in body["actions"])
    assert "tool-call limit" in body["reply"].lower()
