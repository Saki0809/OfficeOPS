"""Unit & integration tests for the isolated EVA -> Supervisor gateway."""

from __future__ import annotations

import os
from unittest.mock import AsyncMock, patch

import httpx
from fastapi.testclient import TestClient

os.environ["EVA_GATEWAY_TOKEN"] = "test-secret-token-xyz-123"
os.environ["SUPERVISOR_CHAT_URL"] = "http://127.0.0.1:8001/api/agent/chat"
os.environ["ALLOWED_EMPLOYEE_IDS"] = "EMP-101,EMP001"
os.environ["RATE_LIMIT_PER_MINUTE"] = "5"

from app.config import get_settings  # noqa: E402
from app.main import app, reset_rate_limiter  # noqa: E402

get_settings.cache_clear()
client = TestClient(app)


def _headers(token: str = "test-secret-token-xyz-123") -> dict[str, str]:
    return {"X-OfficeOps-Token": token}


def _payload(employee_id: str = "EMP-101", session_id: str = "sess-1", message: str = "My laptop charger is broken"):
    return {
        "employee_id": employee_id,
        "session_id": session_id,
        "message": message,
        "language": "en",
        "channel": "voice",
    }


def test_health_exposes_no_secrets():
    reset_rate_limiter()
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.json()["token_configured"] is True
    assert "test-secret-token" not in r.text


def test_missing_or_invalid_token_rejected():
    reset_rate_limiter()
    r1 = client.post("/api/eva/supervisor", json=_payload())
    assert r1.status_code == 401
    r2 = client.post("/api/eva/supervisor", json=_payload(), headers=_headers("wrong-token"))
    assert r2.status_code == 401


def test_disallowed_employee_rejected():
    reset_rate_limiter()
    r = client.post("/api/eva/supervisor", json=_payload(employee_id="EMP-999"), headers=_headers())
    assert r.status_code == 403


def test_extra_fields_rejected():
    reset_rate_limiter()
    bad = {**_payload(), "is_admin": True}
    r = client.post("/api/eva/supervisor", json=bad, headers=_headers())
    assert r.status_code == 422


def test_confirmation_workflow_passthrough():
    reset_rate_limiter()
    mock_resp = httpx.Response(
        200,
        json={
            "session_id": "sess-1",
            "reply": "Please confirm creating a ticket for your broken charger.",
            "domain": "it_support",
            "language": "en",
            "actions": [
                {
                    "tool": "create_it_ticket",
                    "arguments": {"issue": "Laptop charger broken", "category": "hardware", "priority": "medium"},
                    "status": "pending_confirmation",
                    "result": None,
                    "error": None,
                }
            ],
            "requires_confirmation": True,
        },
    )
    with patch("app.main.httpx.AsyncClient.post", new=AsyncMock(return_value=mock_resp)) as mocked:
        r = client.post("/api/eva/supervisor", json=_payload(), headers=_headers())
        assert r.status_code == 200
        data = r.json()
        assert data["requires_confirmation"] is True
        assert data["session_id"] == "sess-1"
        assert data["actions"][0]["status"] == "pending_confirmation"
        # Verify exact forwarding without auto-confirmation
        sent_json = mocked.call_args.kwargs["json"]
        assert sent_json["employee_id"] == "EMP-101"
        assert sent_json["session_id"] == "sess-1"
        assert sent_json["message"] == "My laptop charger is broken"


def test_supervisor_timeout_returns_504():
    reset_rate_limiter()
    with patch("app.main.httpx.AsyncClient.post", new=AsyncMock(side_effect=httpx.TimeoutException("timeout"))):
        r = client.post("/api/eva/supervisor", json=_payload(), headers=_headers())
        assert r.status_code == 504


def test_rate_limit_enforced():
    reset_rate_limiter()
    mock_resp = httpx.Response(
        200,
        json={
            "session_id": "sess-rl",
            "reply": "ok",
            "domain": "general",
            "language": "en",
            "actions": [],
            "requires_confirmation": False,
        },
    )
    with patch("app.main.httpx.AsyncClient.post", new=AsyncMock(return_value=mock_resp)):
        codes = [client.post("/api/eva/supervisor", json=_payload(session_id="sess-rl"), headers=_headers()).status_code for _ in range(6)]
    assert codes[:5] == [200] * 5
    assert codes[5] == 429
