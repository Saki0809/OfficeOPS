"""End-to-end backend tests for OfficeOps AI covering auth, RBAC, voice agent workflows,
tickets, technician matching, assets, inventory, onboarding, and device heartbeats."""

import os
import tempfile
from fastapi.testclient import TestClient

# Isolate tests on a fresh temporary SQLite DB before importing app
_TMP_DB = os.path.join(tempfile.gettempdir(), "officeops_pytest.db")
if os.path.exists(_TMP_DB):
    os.remove(_TMP_DB)
os.environ["LOCAL_DB_PATH"] = _TMP_DB
os.environ["SUPABASE_URL"] = ""
os.environ["SARVAM_API_KEY"] = ""
os.environ["GEMINI_API_KEY"] = ""
os.environ["LLM_PROVIDER"] = "fallback"

from app.main import app  # noqa: E402

client = TestClient(app)


def _login(email: str) -> dict[str, str]:
    resp = client.post("/api/auth/login", json={"email": email})
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_system_status_and_auth():
    st = client.get("/api/system/status")
    assert st.status_code == 200
    assert st.json()["data_mode"] == "local_dev"
    assert st.json()["provider_mode"] == "dev_fallback"

    # Unauthenticated request must fail
    assert client.get("/api/dashboard/overview").status_code == 401

    headers = _login("saketh@officeops.ai")
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["user"]["role"] == "employee"


def test_demo1_laptop_slow_context_and_ticket_creation():
    headers = _login("saketh@officeops.ai")
    r1 = client.post(
        "/api/agent/chat",
        headers=headers,
        json={"message": "My laptop is slow again.", "include_tts": False},
    )
    assert r1.status_code == 200, r1.text
    d1 = r1.json()
    assert "92.1" in d1["reply"]
    assert d1["pending_confirmation"] is not None
    conv_id = d1["conversation_id"]

    # Confirm creating ticket
    r2 = client.post(
        "/api/agent/chat",
        headers=headers,
        json={
            "message": "Yes, please create the ticket",
            "conversation_id": conv_id,
            "confirm_action": True,
            "pending_action_id": d1["pending_confirmation"]["id"],
            "include_tts": False,
        },
    )
    assert r2.status_code == 200, r2.text
    d2 = r2.json()
    assert "TKT-" in d2["reply"]
    assert d2["tool_calls"][0]["result"]["ok"] is True
    assert d2["tool_calls"][0]["result"]["ticket"]["priority"] == "high"  # upgraded due to recurring issue


def test_telugu_ticket_creation():
    headers = _login("saketh@officeops.ai")
    resp = client.post(
        "/api/agent/chat",
        headers=headers,
        json={"message": "నా laptop పని చేయడం లేదు. IT support కి ticket raise చేయి.", "language": "auto", "include_tts": False},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["language"] == "te-IN"
    assert data["intent"] == "TICKET_CREATION"
    assert "TKT-" in data["reply"]


def test_tenglish_monitor_check_and_allocate():
    headers = _login("saketh@officeops.ai")
    r1 = client.post(
        "/api/agent/chat",
        headers=headers,
        json={"message": "Naaku extra monitor kavali. Inventory lo available undha?", "include_tts": False},
    )
    assert r1.status_code == 200, r1.text
    d1 = r1.json()
    assert d1["language"] == "tenglish"
    assert "2" in d1["reply"]
    assert d1["pending_confirmation"] is not None


def test_demo2_hr_onboarding_five_developers_shortage():
    # Employee should be forbidden from onboarding
    emp_headers = _login("saketh@officeops.ai")
    denied = client.post(
        "/api/onboarding",
        headers=emp_headers,
        json={"count": 2, "role_title": "Developer"},
    )
    assert denied.status_code == 403

    hr_headers = _login("priya.hr@officeops.ai")
    r1 = client.post(
        "/api/agent/chat",
        headers=hr_headers,
        json={"message": "Five developers are joining next Monday. Prepare their onboarding.", "include_tts": False},
    )
    assert r1.status_code == 200, r1.text
    d1 = r1.json()
    assert d1["intent"] == "EMPLOYEE_ONBOARDING"
    assert "5 onboarding" in d1["reply"]
    assert "4 laptops" in d1["reply"]
    assert "1 additional laptop" in d1["reply"]
    assert d1["pending_confirmation"] is not None

    # Confirm purchase request
    r2 = client.post(
        "/api/agent/chat",
        headers=hr_headers,
        json={
            "message": "Yes, create the purchase request",
            "conversation_id": d1["conversation_id"],
            "confirm_action": True,
            "pending_action_id": d1["pending_confirmation"]["id"],
            "include_tts": False,
        },
    )
    assert r2.status_code == 200
    assert "PR-" in r2.json()["reply"]


def test_demo3_device_heartbeat_and_health_rules():
    hb = client.post(
        "/api/devices/heartbeat",
        json={
            "device_identifier": "DEV-TEST-01",
            "hostname": "pytest-laptop",
            "cpu_percent": 42.5,
            "ram_percent": 91.2,
            "disk_percent": 55.0,
            "available_memory_gb": 1.4,
            "network_connected": True,
            "os_info": "Windows 11",
        },
    )
    assert hb.status_code == 200
    assert hb.json()["health_status"] == "critical"

    admin_headers = _login("admin@officeops.ai")
    devs = client.get("/api/devices", headers=admin_headers)
    assert devs.status_code == 200
    matched = [d for d in devs.json()["devices"] if d["device_identifier"] == "DEV-TEST-01"]
    assert len(matched) == 1
    assert matched[0]["is_real_agent"] is True


def test_knowledge_search_and_dashboard_analytics():
    headers = _login("admin@officeops.ai")
    kb = client.post("/api/knowledge/search", headers=headers, json={"query": "laptop replacement policy"})
    assert kb.status_code == 200
    assert len(kb.json()["entries"]) >= 1

    ov = client.get("/api/dashboard/overview", headers=headers)
    assert ov.status_code == 200
    assert ov.json()["total_employees"] >= 8

    an = client.get("/api/dashboard/analytics", headers=headers)
    assert an.status_code == 200
    assert len(an.json()["tickets_by_department"]) >= 1
