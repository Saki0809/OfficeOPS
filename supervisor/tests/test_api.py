"""API tests for FastAPI structure, config, schemas, docs, and wired /api/agent/chat."""

from types import SimpleNamespace
from typing import Any

from fastapi.testclient import TestClient

from app.agent import SupervisorAgent
from app.backend_client import BackendClient
from app.config import Settings
from app.main import create_app
from app.session_store import SessionStore


class _EchoResponder:
    """Minimal offline Gemini fake for testing API wiring in test_api.py."""

    async def generate(self, *, model: str, contents: list[Any], config: Any) -> Any:
        last_text = contents[-1].parts[0].text
        return SimpleNamespace(
            candidates=[
                SimpleNamespace(
                    content=SimpleNamespace(
                        parts=[SimpleNamespace(text=f"Echo ({model}): {last_text}", function_call=None)]
                    )
                )
            ],
            text=f"Echo ({model}): {last_text}",
        )


def _client() -> TestClient:
    agent = SupervisorAgent(
        backend_client=BackendClient(use_mock=True),
        session_store=SessionStore(),
        gemini_responder=_EchoResponder(),
    )
    return TestClient(create_app(agent=agent))


def test_settings_defaults_have_no_supabase_fields() -> None:
    settings = Settings(_env_file=None)
    assert settings.use_mock_backend is True
    assert settings.gemini_model == "gemini-3.5-flash-lite"
    assert settings.backend_base_url.startswith("http")
    field_names = set(Settings.model_fields.keys())
    assert all("supabase" not in name.lower() for name in field_names)


def test_health_endpoint() -> None:
    response = _client().get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["service"] == "OfficeOps AI Supervisor Agent"
    assert isinstance(data["use_mock_backend"], bool)
    assert isinstance(data["gemini_configured"], bool)
    assert "gemini_api_key" not in data


def test_openapi_and_swagger_docs_available() -> None:
    client = _client()
    openapi_resp = client.get("/openapi.json")
    assert openapi_resp.status_code == 200
    paths = openapi_resp.json()["paths"]
    assert "/health" in paths
    assert "/api/agent/chat" in paths

    docs_resp = client.get("/docs")
    assert docs_resp.status_code == 200


def test_chat_accepts_english_telugu_tenglish() -> None:
    client = _client()
    samples = [
        ("en", "web", "My VPN is not connecting.", "general"),
        ("te", "voice", "నా లాప్‌టాప్ పని చేయడం లేదు.", "general"),
        ("tenglish", "voice", "Naaku 2 days casual leave kavali.", "hr"),
    ]
    for lang, channel, message, expected_domain in samples:
        payload = {
            "employee_id": "EMP001",
            "session_id": f"sess-{lang}",
            "message": message,
            "language": lang,
            "channel": channel,
        }
        response = client.post("/api/agent/chat", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data["session_id"] == f"sess-{lang}"
        assert data["language"] == lang
        assert data["domain"] == expected_domain
        assert data["actions"] == []
        assert data["requires_confirmation"] is False
        assert message in data["reply"]


def test_chat_uses_default_language_and_channel_and_trims_input() -> None:
    response = _client().post(
        "/api/agent/chat",
        json={
            "employee_id": "  EMP002  ",
            "session_id": "  sess-defaults  ",
            "message": "  Need a new mouse  ",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["session_id"] == "sess-defaults"
    assert data["language"] == "en"
    assert "Need a new mouse" in data["reply"]


def test_chat_validation_rejects_invalid_payloads() -> None:
    client = _client()
    invalid_cases = [
        # Missing required fields
        {"employee_id": "EMP001"},
        # Whitespace-only message
        {"employee_id": "EMP001", "session_id": "s1", "message": "   "},
        # Unsupported language
        {"employee_id": "EMP001", "session_id": "s1", "message": "hi", "language": "fr"},
        # Unsupported channel
        {"employee_id": "EMP001", "session_id": "s1", "message": "hi", "channel": "fax"},
    ]
    for payload in invalid_cases:
        response = client.post("/api/agent/chat", json=payload)
        assert response.status_code == 422
        body = response.json()
        assert body["error"] == "validation_error"
        assert isinstance(body["detail"], list)
