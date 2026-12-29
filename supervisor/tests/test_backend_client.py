"""Stage 2 tests for BackendClient (mock mode, real HTTP mode, failures, idempotency)."""

import asyncio
import json
from pathlib import Path
from typing import Any

import httpx

from app.backend_client import BackendClient, BackendEndpoints

ENVELOPE_KEYS = {"ok", "status", "data", "error"}


def _assert_envelope(result: dict[str, Any]) -> None:
    assert set(result.keys()) == ENVELOPE_KEYS
    assert isinstance(result["ok"], bool)
    assert isinstance(result["status"], str)


# ---------------------------------------------------------------------------
# Mock mode: all 4 domains
# ---------------------------------------------------------------------------


def test_mock_it_support_create_and_fetch() -> None:
    async def run() -> None:
        client = BackendClient(use_mock=True)

        created = await client.create_it_ticket(
            employee_id="EMP001",
            issue="Office WiFi keeps dropping",
            category="network",
            priority="high",
        )
        _assert_envelope(created)
        assert created["ok"] is True
        assert created["status"] == "confirmed"
        ticket_id = created["data"]["ticket_id"]

        fetched = await client.get_it_tickets(employee_id="EMP001", ticket_id=ticket_id)
        _assert_envelope(fetched)
        assert fetched["ok"] is True
        assert fetched["data"]["issue"] == "Office WiFi keeps dropping"

        listing = await client.get_it_tickets(employee_id="EMP001")
        assert listing["ok"] is True
        assert len(listing["data"]["tickets"]) == 2

        missing = await client.get_it_tickets(employee_id="EMP001", ticket_id="IT-9999")
        _assert_envelope(missing)
        assert missing["ok"] is False
        assert missing["status"] == "not_found"

    asyncio.run(run())


def test_mock_hr_balance_leave_and_policy() -> None:
    async def run() -> None:
        client = BackendClient(use_mock=True)

        balance = await client.get_leave_balance(employee_id="EMP001")
        _assert_envelope(balance)
        assert balance["ok"] is True
        assert balance["data"]["balances"]["casual"] == 8

        missing_balance = await client.get_leave_balance(employee_id="EMP999")
        _assert_envelope(missing_balance)
        assert missing_balance["ok"] is False
        assert missing_balance["status"] == "not_found"

        leave = await client.submit_leave_request(
            employee_id="EMP001",
            leave_type="casual",
            start_date="2027-01-05",
            end_date="2027-01-06",
            reason="Family event",
        )
        _assert_envelope(leave)
        assert leave["ok"] is True
        assert leave["data"]["days"] == 2
        assert leave["data"]["status"] == "pending_approval"

        policy = await client.get_hr_policy(topic="wfh")
        _assert_envelope(policy)
        assert policy["ok"] is True
        assert "Hybrid" in policy["data"]["summary"]

        missing_policy = await client.get_hr_policy(topic="sabbatical")
        assert missing_policy["ok"] is False
        assert missing_policy["status"] == "not_found"

    asyncio.run(run())


def test_mock_assets_list_and_request() -> None:
    async def run() -> None:
        client = BackendClient(use_mock=True)

        assets = await client.get_employee_assets(employee_id="EMP001")
        _assert_envelope(assets)
        assert assets["ok"] is True
        assert len(assets["data"]["assets"]) == 2

        req = await client.create_asset_request(
            employee_id="EMP001",
            asset_type="laptop",
            request_type="replacement",
            reason="Battery drains in 30 minutes",
        )
        _assert_envelope(req)
        assert req["ok"] is True
        assert req["data"]["request_type"] == "replacement"

        bad_type = await client.create_asset_request(
            employee_id="EMP001",
            asset_type="laptop",
            request_type="borrow",
        )
        assert bad_type["ok"] is False
        assert bad_type["status"] == "validation_error"

    asyncio.run(run())


def test_mock_inventory_stock_and_request() -> None:
    async def run() -> None:
        client = BackendClient(use_mock=True)

        stock = await client.check_inventory_stock(item_name="mouse")
        _assert_envelope(stock)
        assert stock["ok"] is True
        assert stock["data"]["available"] == 14

        req = await client.create_inventory_request(
            employee_id="EMP001",
            item_name="mouse",
            quantity=2,
            reason="New joiners",
        )
        _assert_envelope(req)
        assert req["ok"] is True
        assert req["data"]["remaining_stock"] == 12

        out_of_stock = await client.create_inventory_request(
            employee_id="EMP001",
            item_name="charger",
            quantity=1,
        )
        _assert_envelope(out_of_stock)
        assert out_of_stock["ok"] is False
        assert out_of_stock["status"] == "out_of_stock"

        bad_qty = await client.create_inventory_request(
            employee_id="EMP001",
            item_name="mouse",
            quantity=0,
        )
        assert bad_qty["ok"] is False
        assert bad_qty["status"] == "validation_error"

    asyncio.run(run())


def test_mock_write_idempotency_prevents_duplicates() -> None:
    async def run() -> None:
        client = BackendClient(use_mock=True)

        first_ticket = await client.create_it_ticket(
            employee_id="EMP001",
            issue="Keyboard stuck",
            idempotency_key="idem-ticket-1",
        )
        second_ticket = await client.create_it_ticket(
            employee_id="EMP001",
            issue="Keyboard stuck",
            idempotency_key="idem-ticket-1",
        )
        assert first_ticket["data"]["ticket_id"] == second_ticket["data"]["ticket_id"]
        listing = await client.get_it_tickets(employee_id="EMP001")
        assert len(listing["data"]["tickets"]) == 2  # 1 seed + 1 created

        first_inv = await client.create_inventory_request(
            employee_id="EMP001",
            item_name="headset",
            quantity=1,
            idempotency_key="idem-inv-1",
        )
        second_inv = await client.create_inventory_request(
            employee_id="EMP001",
            item_name="headset",
            quantity=1,
            idempotency_key="idem-inv-1",
        )
        assert first_inv["data"]["request_id"] == second_inv["data"]["request_id"]
        stock = await client.check_inventory_stock(item_name="headset")
        assert stock["data"]["available"] == 3  # decremented only once (4 -> 3)

    asyncio.run(run())


def test_mock_validation_rejects_invalid_leave_dates() -> None:
    async def run() -> None:
        client = BackendClient(use_mock=True)
        bad_format = await client.submit_leave_request(
            employee_id="EMP001",
            leave_type="casual",
            start_date="tomorrow",
            end_date="2027-01-02",
        )
        assert bad_format["ok"] is False
        assert bad_format["status"] == "validation_error"

        reversed_dates = await client.submit_leave_request(
            employee_id="EMP001",
            leave_type="casual",
            start_date="2027-01-10",
            end_date="2027-01-05",
        )
        assert reversed_dates["ok"] is False
        assert reversed_dates["status"] == "validation_error"

    asyncio.run(run())


def test_mock_instances_have_isolated_state() -> None:
    async def run() -> None:
        c1 = BackendClient(use_mock=True)
        c2 = BackendClient(use_mock=True)
        await c1.create_it_ticket(employee_id="EMP001", issue="Isolated ticket")
        assert len((await c1.get_it_tickets(employee_id="EMP001"))["data"]["tickets"]) == 2
        assert len((await c2.get_it_tickets(employee_id="EMP001"))["data"]["tickets"]) == 1

    asyncio.run(run())


# ---------------------------------------------------------------------------
# Real HTTP mode (using httpx.MockTransport)
# ---------------------------------------------------------------------------


def test_real_http_calls_all_domains_and_idempotency_headers() -> None:
    seen_requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_requests.append(request)
        path = request.url.path
        if request.method == "POST" and path == "/api/it/tickets":
            return httpx.Response(201, json={"ticket_id": "IT-900", "status": "open"})
        if request.method == "GET" and path == "/api/it/tickets/IT-900":
            return httpx.Response(200, json={"ticket_id": "IT-900", "status": "open"})
        if request.method == "GET" and path == "/api/hr/leaves/balance/EMP001":
            return httpx.Response(200, json={"casual": 7})
        if request.method == "POST" and path == "/api/hr/leaves":
            return httpx.Response(201, json={"request_id": "LV-900", "status": "pending_approval"})
        if request.method == "GET" and path == "/api/hr/policies":
            return httpx.Response(200, json={"topic": "leave", "summary": "Annual leave policy"})
        if request.method == "GET" and path == "/api/assets/employee/EMP001":
            return httpx.Response(200, json=[{"asset_id": "AST-1"}])
        if request.method == "POST" and path == "/api/assets/requests":
            return httpx.Response(201, json={"request_id": "AR-900", "status": "submitted"})
        if request.method == "GET" and path == "/api/inventory/stock":
            return httpx.Response(200, json={"item": "mouse", "available": 5})
        if request.method == "POST" and path == "/api/inventory/requests":
            return httpx.Response(201, json={"request_id": "IR-900", "status": "approved"})
        return httpx.Response(404, json={"detail": f"Unhandled {request.method} {path}"})

    async def run() -> None:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as http_client:
            client = BackendClient(
                base_url="http://backend.local:8001",
                use_mock=False,
                http_client=http_client,
            )

            r1 = await client.create_it_ticket(
                employee_id="EMP001",
                issue="VPN broken",
                idempotency_key="key-it-1",
            )
            r2 = await client.get_it_tickets(employee_id="EMP001", ticket_id="IT-900")
            r3 = await client.get_leave_balance(employee_id="EMP001")
            r4 = await client.submit_leave_request(
                employee_id="EMP001",
                leave_type="sick",
                start_date="2027-01-02",
                end_date="2027-01-02",
                idempotency_key="key-lv-1",
            )
            r5 = await client.get_hr_policy(topic="leave")
            r6 = await client.get_employee_assets(employee_id="EMP001")
            r7 = await client.create_asset_request(
                employee_id="EMP001",
                asset_type="monitor",
                idempotency_key="key-ar-1",
            )
            r8 = await client.check_inventory_stock(item_name="mouse")
            r9 = await client.create_inventory_request(
                employee_id="EMP001",
                item_name="mouse",
                quantity=1,
                idempotency_key="key-ir-1",
            )

            for res in (r1, r2, r3, r4, r5, r6, r7, r8, r9):
                _assert_envelope(res)
                assert res["ok"] is True
                assert res["status"] == "confirmed"

        # Every POST write carries its Idempotency-Key header.
        posts = [r for r in seen_requests if r.method == "POST"]
        assert len(posts) == 4
        assert [p.headers.get("Idempotency-Key") for p in posts] == [
            "key-it-1",
            "key-lv-1",
            "key-ar-1",
            "key-ir-1",
        ]
        # Verify JSON body sent cleanly.
        assert json.loads(posts[0].content.decode())["issue"] == "VPN broken"

    asyncio.run(run())


def test_real_http_custom_endpoints_override() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v2/ops/tickets":
            return httpx.Response(201, json={"id": "T-42"})
        return httpx.Response(404, json={"detail": "wrong path"})

    async def run() -> None:
        custom = BackendEndpoints(it_tickets="/v2/ops/tickets")
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
            client = BackendClient(
                base_url="http://backend.local",
                use_mock=False,
                endpoints=custom,
                http_client=http_client,
            )
            res = await client.create_it_ticket(employee_id="EMP001", issue="Printer jam")
            _assert_envelope(res)
            assert res["ok"] is True
            assert res["data"]["id"] == "T-42"

    asyncio.run(run())


def test_real_http_error_handling_and_no_duplicate_writes() -> None:
    call_counts = {"timeout": 0, "503": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/api/it/tickets":
            call_counts["timeout"] += 1
            raise httpx.ReadTimeout("timed out", request=request)
        if path == "/api/hr/leaves":
            call_counts["503"] += 1
            return httpx.Response(503, json={"detail": "Database temporarily unavailable"})
        if path == "/api/hr/leaves/balance/EMP404":
            return httpx.Response(404, json={"detail": "Employee not found"})
        if path == "/api/assets/employee/CONN":
            raise httpx.ConnectError("connection refused", request=request)
        if path == "/api/hr/policies":
            return httpx.Response(200, text="<html>Not JSON</html>")
        if path == "/api/inventory/stock":
            return httpx.Response(200, json="unexpected-scalar")
        if path == "/api/inventory/requests":
            return httpx.Response(200, json={"success": False, "error": "Out of stock"})
        return httpx.Response(204)

    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
            client = BackendClient(
                base_url="http://backend.local",
                timeout_seconds=1.5,
                use_mock=False,
                http_client=http_client,
            )

            timeout_res = await client.create_it_ticket(employee_id="EMP001", issue="Slow WiFi")
            _assert_envelope(timeout_res)
            assert timeout_res["ok"] is False
            assert timeout_res["status"] == "timeout"
            assert call_counts["timeout"] == 1  # Never retried!

            http_503_res = await client.submit_leave_request(
                employee_id="EMP001",
                leave_type="casual",
                start_date="2027-01-03",
                end_date="2027-01-04",
            )
            _assert_envelope(http_503_res)
            assert http_503_res["ok"] is False
            assert http_503_res["status"] == "http_error"
            assert "503" in http_503_res["error"]
            assert call_counts["503"] == 1  # Never retried!

            not_found_res = await client.get_leave_balance(employee_id="EMP404")
            assert not_found_res["ok"] is False
            assert not_found_res["status"] == "not_found"

            conn_res = await client.get_employee_assets(employee_id="CONN")
            assert conn_res["ok"] is False
            assert conn_res["status"] == "connection_error"

            bad_json_res = await client.get_hr_policy(topic="leave")
            assert bad_json_res["ok"] is False
            assert bad_json_res["status"] == "invalid_response"

            scalar_res = await client.check_inventory_stock(item_name="mouse")
            assert scalar_res["ok"] is False
            assert scalar_res["status"] == "invalid_response"

            app_err_res = await client.create_inventory_request(
                employee_id="EMP001",
                item_name="charger",
                quantity=1,
            )
            assert app_err_res["ok"] is False
            assert app_err_res["status"] == "backend_error"
            assert "Out of stock" in app_err_res["error"]

            empty_res = await client.get_employee_assets(employee_id="EMPTY")
            assert empty_res["ok"] is False
            assert empty_res["status"] == "invalid_response"

    asyncio.run(run())


def test_no_supabase_imports_in_app_package() -> None:
    app_dir = Path(__file__).resolve().parent.parent / "app"
    for py_file in app_dir.glob("*.py"):
        content = py_file.read_text(encoding="utf-8").lower()
        assert "import supabase" not in content
        assert "from supabase" not in content
