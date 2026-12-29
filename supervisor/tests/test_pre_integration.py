"""Pre-integration regression tests: HR intent classification, all 4 domains, and safety."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import httpx
from fastapi.testclient import TestClient

from app.agent import SupervisorAgent, infer_hr_domain
from app.backend_client import BackendClient
from app.main import create_app
from app.schemas import Domain
from app.tools import TOOL_REGISTRY


def _text_resp(text: str) -> Any:
    return SimpleNamespace(
        candidates=[
            SimpleNamespace(
                content=SimpleNamespace(parts=[SimpleNamespace(text=text, function_call=None)])
            )
        ],
        text=text,
    )


def _fc_resp(name: str, args: dict[str, Any] | None = None) -> Any:
    return SimpleNamespace(
        candidates=[
            SimpleNamespace(
                content=SimpleNamespace(
                    parts=[SimpleNamespace(text=None, function_call=SimpleNamespace(name=name, args=args or {}))]
                )
            )
        ],
        text=None,
    )


class _ScriptedGemini:
    def __init__(self, script: list[Any]) -> None:
        self._script = list(script)

    async def generate(self, *, model: str, contents: list[Any], config: Any) -> Any:
        return self._script.pop(0)


def _make_client(script: list[Any], backend: BackendClient | None = None) -> TestClient:
    agent = SupervisorAgent(
        backend_client=backend or BackendClient(use_mock=True),
        gemini_responder=_ScriptedGemini(script),
    )
    return TestClient(create_app(agent=agent))


# ---------------------------------------------------------------------------
# 1. HR intent classification regression tests (supported & unsupported)
# ---------------------------------------------------------------------------


def test_unsupported_leave_cancellation_classified_as_hr_multilingual() -> None:
    # Ensure no cancellation tool was invented or registered.
    assert all("cancel" not in name for name in TOOL_REGISTRY)

    cases = [
        ("en", "Cancel my leave request LV-2001.", "Cancelling leave requests is currently not supported. No change was made."),
        ("tenglish", "Naa leave request LV-2001 cancel cheyyandi.", "Leave cancellation currently support ledu. Emi cancel cheyyaledu."),
        ("te", "నా లీవ్ అభ్యర్థన LV-2001 రద్దు చేయండి.", "లీవ్ రద్దు చేయడం ప్రస్తుతం అందుబాటులో లేదు. ఏ మార్పు చేయలేదు."),
    ]
    for lang, message, reply_text in cases:
        client = _make_client([_text_resp(reply_text)])
        resp = client.post(
            "/api/agent/chat",
            json={
                "employee_id": "EMP001",
                "session_id": f"sess-hr-cancel-{lang}",
                "message": message,
                "language": lang,
                "channel": "voice",
            },
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["domain"] == "hr", message
        assert body["actions"] == []
        assert body["requires_confirmation"] is False
        assert body["reply"] == reply_text


def test_hr_intent_helper_distinguishes_hr_from_general() -> None:
    assert infer_hr_domain("Cancel my leave request LV-2001.") == Domain.HR
    assert infer_hr_domain("Cancel LV-2001") == Domain.HR
    assert infer_hr_domain("What is the WFH policy?") == Domain.HR
    assert infer_hr_domain("Reimbursement rules please") == Domain.HR
    assert infer_hr_domain("నాకు ఎన్ని సెలవులు ఉన్నాయి?") == Domain.HR
    assert infer_hr_domain("Hello, how are you?") is None
    assert infer_hr_domain("What is the weather in Hyderabad?") is None
    assert infer_hr_domain("Check IT security policy") is None
    assert infer_hr_domain("Three monitors needed") is None


def test_tool_domain_takes_precedence_over_hr_fallback() -> None:
    # Even if the user mentions "leave" in an IT ticket request, tool domain wins.
    client = _make_client(
        [
            _fc_resp("create_it_ticket", {"issue": "VPN fails when accessing leave portal", "category": "network", "priority": "medium"}),
        ]
    )
    resp = client.post(
        "/api/agent/chat",
        json={
            "employee_id": "EMP001",
            "session_id": "sess-precedence",
            "message": "My VPN fails when opening the leave portal",
            "language": "en",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["domain"] == "it_support"
    assert body["requires_confirmation"] is True
    assert body["actions"][0]["tool"] == "create_it_ticket"


def test_supported_hr_no_tool_clarification_still_classified_as_hr() -> None:
    # e.g. missing leave dates -> Gemini asks clarifying question with no tool call.
    client = _make_client([_text_resp("Which dates and leave type would you like to apply for?")])
    resp = client.post(
        "/api/agent/chat",
        json={
            "employee_id": "EMP001",
            "session_id": "sess-hr-clarify",
            "message": "I want to apply for leave",
            "language": "en",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["domain"] == "hr"
    assert body["actions"] == []
    assert body["requires_confirmation"] is False


# ---------------------------------------------------------------------------
# 2. Full four-domain workflow validation (exact existing tools & schemas)
# ---------------------------------------------------------------------------


def test_it_support_create_ticket_and_check_specific_ticket_status() -> None:
    backend = BackendClient(use_mock=True)
    client = _make_client(
        [
            _fc_resp("create_it_ticket", {"issue": "Printer jam on 3rd floor", "category": "printer", "priority": "low"}),
            _fc_resp("get_it_tickets", {"ticket_id": "IT-1002"}),
            _text_resp("Ticket IT-1002 is currently open."),
        ],
        backend=backend,
    )
    r1 = client.post(
        "/api/agent/chat",
        json={"employee_id": "EMP001", "session_id": "s-it-full", "message": "Raise printer ticket", "language": "en"},
    ).json()
    assert r1["domain"] == "it_support"
    assert r1["requires_confirmation"] is True
    assert r1["actions"][0]["status"] == "pending_confirmation"

    r2 = client.post(
        "/api/agent/chat",
        json={"employee_id": "EMP001", "session_id": "s-it-full", "message": "yes", "language": "en"},
    ).json()
    assert r2["domain"] == "it_support"
    assert r2["actions"][0]["status"] == "confirmed"
    assert r2["actions"][0]["result"]["ticket_id"] == "IT-1002"

    r3 = client.post(
        "/api/agent/chat",
        json={"employee_id": "EMP001", "session_id": "s-it-full", "message": "Check status of IT-1002", "language": "en"},
    ).json()
    assert r3["domain"] == "it_support"
    assert r3["requires_confirmation"] is False
    assert r3["actions"][0]["tool"] == "get_it_tickets"
    assert r3["actions"][0]["status"] == "confirmed"
    assert r3["actions"][0]["result"]["ticket_id"] == "IT-1002"


def test_asset_management_confirmed_asset_request_and_read() -> None:
    backend = BackendClient(use_mock=True)
    client = _make_client(
        [
            _fc_resp("get_employee_assets", {}),
            _text_resp("You have a laptop and monitor assigned."),
            _fc_resp("create_asset_request", {"asset_type": "monitor", "request_type": "new", "reason": "Dual screen setup"}),
        ],
        backend=backend,
    )
    r1 = client.post(
        "/api/agent/chat",
        json={"employee_id": "EMP001", "session_id": "s-ast-full", "message": "Show my assets", "language": "en"},
    ).json()
    assert r1["domain"] == "asset_management"
    assert r1["requires_confirmation"] is False
    assert r1["actions"][0]["status"] == "confirmed"

    r2 = client.post(
        "/api/agent/chat",
        json={"employee_id": "EMP001", "session_id": "s-ast-full", "message": "Request a new monitor", "language": "en"},
    ).json()
    assert r2["domain"] == "asset_management"
    assert r2["requires_confirmation"] is True
    assert r2["actions"][0]["tool"] == "create_asset_request"
    assert r2["actions"][0]["status"] == "pending_confirmation"
    assert backend._mock_state["asset_requests"] == []

    r3 = client.post(
        "/api/agent/chat",
        json={"employee_id": "EMP001", "session_id": "s-ast-full", "message": "confirm", "language": "en"},
    ).json()
    assert r3["domain"] == "asset_management"
    assert r3["requires_confirmation"] is False
    assert r3["actions"][0]["status"] == "confirmed"
    assert r3["actions"][0]["result"]["request_id"] in r3["reply"]
    assert len(backend._mock_state["asset_requests"]) == 1


# ---------------------------------------------------------------------------
# 3. Safety checks: missing/invalid args & uncertain backend failures
# ---------------------------------------------------------------------------


def test_missing_or_invalid_tool_arguments_handled_safely_without_writes() -> None:
    backend = BackendClient(use_mock=True)
    client = _make_client(
        [
            _fc_resp("submit_leave_request", {"leave_type": "casual", "start_date": "2027-01-10"}),  # missing end_date
            _text_resp("Please provide the end date for your casual leave."),
            _fc_resp("create_inventory_request", {"item_name": "mouse", "quantity": -2}),  # negative qty
            _text_resp("Quantity must be a positive whole number."),
        ],
        backend=backend,
    )

    r1 = client.post(
        "/api/agent/chat",
        json={"employee_id": "EMP001", "session_id": "s-invalid", "message": "Apply leave", "language": "en"},
    ).json()
    assert r1["domain"] == "hr"
    assert r1["requires_confirmation"] is False
    assert r1["actions"][0]["status"] == "failed"
    assert "end_date" in (r1["actions"][0]["error"] or "")
    assert backend._mock_state["leave_requests"] == []

    r2 = client.post(
        "/api/agent/chat",
        json={"employee_id": "EMP001", "session_id": "s-invalid", "message": "Request -2 mice", "language": "en"},
    ).json()
    assert r2["domain"] == "inventory"
    assert r2["requires_confirmation"] is False
    assert r2["actions"][0]["status"] == "failed"
    assert backend._mock_state["inventory_requests"] == []


def test_backend_timeout_on_confirmed_write_reports_failure_honestly() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("backend timeout", request=request)

    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
            backend = BackendClient(
                base_url="http://backend.local",
                timeout_seconds=1.0,
                use_mock=False,
                http_client=http_client,
            )
            client = _make_client(
                [_fc_resp("submit_leave_request", {"leave_type": "sick", "start_date": "2027-01-12", "end_date": "2027-01-12"})],
                backend=backend,
            )
            r1 = client.post(
                "/api/agent/chat",
                json={"employee_id": "EMP001", "session_id": "s-timeout", "message": "Sick leave Jan 12", "language": "en"},
            ).json()
            assert r1["requires_confirmation"] is True

            r2 = client.post(
                "/api/agent/chat",
                json={"employee_id": "EMP001", "session_id": "s-timeout", "message": "yes", "language": "en"},
            ).json()
            assert r2["domain"] == "hr"
            assert r2["requires_confirmation"] is False
            assert r2["actions"][0]["status"] == "failed"
            assert "timed out" in (r2["actions"][0]["error"] or "").lower()
            assert "confirmed!" not in r2["reply"].lower()
            assert "could not complete" in r2["reply"].lower()

    asyncio.run(run())
