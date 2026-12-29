"""Stage 5 hardening tests: concurrency, path safety, secret non-leakage, CORS, and edge cases."""

from __future__ import annotations

import asyncio
import logging
from types import SimpleNamespace
from typing import Any

import httpx
from fastapi.testclient import TestClient

from app.agent import GoogleGenAIResponder, SupervisorAgent
from app.backend_client import BackendClient
from app.config import Settings
from app.main import create_app
from app.schemas import ChatRequest, Language
from app.session_store import SessionStore
from app.tools import TOOL_REGISTRY


def _fc(name: str, args: Any) -> Any:
    return SimpleNamespace(
        candidates=[
            SimpleNamespace(
                content=SimpleNamespace(parts=[SimpleNamespace(text=None, function_call=SimpleNamespace(name=name, args=args))])
            )
        ],
        text=None,
    )


def _text(text: str) -> Any:
    return SimpleNamespace(
        candidates=[
            SimpleNamespace(
                content=SimpleNamespace(parts=[SimpleNamespace(text=text, function_call=None)])
            )
        ],
        text=text,
    )


class _SlowWriteBackend(BackendClient):
    """Mock backend with artificial async latency to expose concurrency bugs."""

    def __init__(self) -> None:
        super().__init__(use_mock=True)
        self.write_count = 0

    async def create_it_ticket(self, **kwargs: Any) -> dict[str, Any]:
        await asyncio.sleep(0.05)
        self.write_count += 1
        return await super().create_it_ticket(**kwargs)


class _ScriptedResponder:
    def __init__(self, responses: list[Any]) -> None:
        self._responses = list(responses)

    async def generate(self, *, model: str, contents: list[Any], config: Any) -> Any:
        return self._responses.pop(0)


def test_concurrent_duplicate_confirmations_execute_write_once() -> None:
    async def run() -> None:
        backend = _SlowWriteBackend()
        responder = _ScriptedResponder(
            [
                _fc("create_it_ticket", {"issue": "WiFi drops every 10 minutes", "priority": "high"}),
                _text("No pending action to confirm."),
                _text("No pending action to confirm."),
            ]
        )
        agent = SupervisorAgent(backend_client=backend, gemini_responder=responder)

        staged = await agent.handle_chat(
            ChatRequest(employee_id="EMP001", session_id="s-conc", message="WiFi drops", language=Language.EN)
        )
        assert staged.requires_confirmation is True

        # Fire 3 simultaneous confirmations for the same employee + session.
        req = ChatRequest(employee_id="EMP001", session_id="s-conc", message="yes", language=Language.EN)
        results = await asyncio.gather(
            agent.handle_chat(req),
            agent.handle_chat(req),
            agent.handle_chat(req),
        )

        confirmed = [r for r in results if any(a.status.value == "confirmed" for a in r.actions)]
        assert len(confirmed) == 1
        assert backend.write_count == 1
        # Lock manager must clean up idle entries after use.
        assert agent._session_locks._entries == {}

    asyncio.run(run())


def test_path_parameters_are_url_encoded_against_traversal() -> None:
    seen_raw_paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_raw_paths.append(request.url.raw_path.decode("ascii"))
        return httpx.Response(200, json={"ok": True})

    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
            client = BackendClient(base_url="http://backend.local", use_mock=False, http_client=http_client)
            await client.get_leave_balance(employee_id="EMP001/../EMP002")
            await client.get_employee_assets(employee_id="EMP001/../../admin")
            await client.get_it_tickets(employee_id="EMP001", ticket_id="IT-1/../../secret")

    asyncio.run(run())
    assert all("%2F" in p or "%2f" in p for p in seen_raw_paths)
    assert all("/../" not in p for p in seen_raw_paths)


def test_backend_client_rejects_bool_quantity_directly() -> None:
    async def run() -> None:
        client = BackendClient(use_mock=True)
        res = await client.create_inventory_request(
            employee_id="EMP001",
            item_name="mouse",
            quantity=True,  # type: ignore[arg-type]
        )
        assert res["ok"] is False
        assert res["status"] == "validation_error"

    asyncio.run(run())


def test_malformed_non_dict_function_call_args_handled_gracefully() -> None:
    responder = _ScriptedResponder(
        [
            _fc("get_hr_policy", "not-a-dict"),
            _text("Sorry, I ran into an argument error. Could you tell me which HR policy you need?"),
        ]
    )
    agent = SupervisorAgent(backend_client=BackendClient(use_mock=True), gemini_responder=responder)
    client = TestClient(create_app(agent=agent))

    resp = client.post(
        "/api/agent/chat",
        json={"employee_id": "EMP001", "session_id": "s-bad-args", "message": "policy", "language": "en"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["actions"][0]["status"] == "failed"
    assert body["actions"][0]["tool"] == "get_hr_policy"


def test_empty_gemini_candidate_falls_back_safely() -> None:
    empty_response = SimpleNamespace(candidates=[], text=None)
    agent = SupervisorAgent(
        backend_client=BackendClient(use_mock=True),
        gemini_responder=_ScriptedResponder([empty_response]),
    )
    client = TestClient(create_app(agent=agent))

    resp = client.post(
        "/api/agent/chat",
        json={"employee_id": "EMP001", "session_id": "s-empty", "message": "hi", "language": "en"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["actions"] == []
    assert body["requires_confirmation"] is False
    assert "rephrase" in body["reply"].lower()


def test_no_secret_leakage_in_error_responses_or_logs(caplog: Any) -> None:
    fake_secret = "AIzaSy-SUPER-SECRET-TEST-KEY-12345"

    class _LeakingSDK:
        async def generate(self, **kwargs: Any) -> Any:
            raise RuntimeError(f"Failed calling Gemini with key={fake_secret}")

    async def run() -> None:
        responder = GoogleGenAIResponder(api_key=fake_secret)
        # Monkeypatch internal client to simulate an SDK exception containing the API key.
        responder._client = SimpleNamespace(
            aio=SimpleNamespace(
                models=SimpleNamespace(
                    generate_content=lambda **kw: _LeakingSDK().generate(**kw)
                )
            )
        )  # type: ignore[assignment]
        agent = SupervisorAgent(
            settings=Settings(gemini_api_key=fake_secret, use_mock_backend=True),
            gemini_responder=responder,
        )
        client = TestClient(create_app(agent=agent))

        with caplog.at_level(logging.WARNING):
            resp = client.post(
                "/api/agent/chat",
                json={"employee_id": "EMP001", "session_id": "s-leak", "message": "hello", "language": "en"},
            )
        assert resp.status_code == 502
        assert fake_secret not in resp.text
        assert fake_secret not in caplog.text

    asyncio.run(run())


def test_wildcard_cors_disables_credentials() -> None:
    agent = SupervisorAgent(
        settings=Settings(cors_origins=["*"], use_mock_backend=True),
        gemini_responder=_ScriptedResponder([_text("ok")]),
    )
    client = TestClient(create_app(agent=agent))
    resp = client.options(
        "/api/agent/chat",
        headers={
            "Origin": "https://evil.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert resp.headers.get("access-control-allow-credentials") != "true"


def test_every_registered_write_tool_has_confirmation_flag() -> None:
    write_tools = [spec for spec in TOOL_REGISTRY.values() if spec.is_write]
    assert len(write_tools) >= 4
    for spec in write_tools:
        assert spec.requires_confirmation is True
