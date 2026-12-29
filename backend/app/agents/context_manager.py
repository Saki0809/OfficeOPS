"""Context-aware database retrieval for the OfficeOps Supervisor Agent."""

from __future__ import annotations

from typing import Any
from app.schemas.models import AuthUser
from app.services.db_service import db_service


def retrieve_user_context(user: AuthUser, message: str) -> dict[str, Any]:
    """Retrieve only relevant live company context for the authenticated employee."""
    lower = (message or "").lower()
    ctx: dict[str, Any] = {
        "authenticated_role": user.role,
        "department": user.department_name,
    }

    # Always include user's assigned laptop/device & recent ticket summary if IT/device/ticket related
    if any(w in lower for w in [
        "laptop", "pc", "computer", "slow", "hang", "freeze", "cpu", "ram", "disk",
        "device", "system", "ticket", "issue", "complaint", "crash", "vpn", "wifi",
        "internet", "boot", "not working", "pani", "ల్యాప్", "టికెట్", "సమస్య", "previous", "status", "health", "offline",
    ]):
        devices = db_service.get_enriched_devices()
        user_devices = [d for d in devices if d.get("assigned_employee_id") == user.employee_id]
        if user_devices:
            d = user_devices[0]
            ctx["assigned_device"] = {
                "hostname": d["hostname"],
                "device_identifier": d["device_identifier"],
                "asset_tag": d.get("asset_tag"),
                "asset_name": d.get("asset_name"),
                "health_status": d["health_status"],
                "cpu_percent": d["cpu_percent"],
                "ram_percent": d["ram_percent"],
                "disk_percent": d["disk_percent"],
                "available_memory_gb": d["available_memory_gb"],
                "network_connected": d["network_connected"],
                "last_heartbeat": d["last_heartbeat"],
                "is_fresh": d["is_fresh"],
                "is_real_agent": d["is_real_agent"],
            }
        if user.role in ("admin", "technician"):
            ctx["offline_devices"] = [
                {"hostname": d["hostname"], "last_heartbeat": d["last_heartbeat"]}
                for d in devices if d["health_status"] == "offline"
            ]

        user_tickets = db_service.get_enriched_tickets(employee_id=user.employee_id)
        ctx["recent_user_tickets"] = [
            {
                "ticket_number": t["ticket_number"],
                "title": t["title"],
                "category": t["category"],
                "priority": t["priority"],
                "status": t["status"],
                "technician_name": t.get("technician_name"),
                "created_at": t["created_at"],
            }
            for t in user_tickets[:5]
        ]

    # Asset / inventory context
    if any(w in lower for w in [
        "monitor", "laptop", "inventory", "stock", "available", "allocate", "extra",
        "mouse", "keyboard", "headset", "charger", "equipment", "asset", "kavali", "undha", "unnaya", "onboard", "join", "developer",
    ]):
        avail_assets = db_service.list_rows("assets", {"status": "available"})
        by_cat: dict[str, int] = {}
        for a in avail_assets:
            by_cat[a["category"]] = by_cat.get(a["category"], 0) + 1
        ctx["available_assets_by_category"] = by_cat
        if user.role in ("admin", "hr", "technician"):
            inv = db_service.list_rows("inventory")
            ctx["inventory_snapshot"] = [
                {"item_name": i["item_name"], "category": i["category"], "quantity": i["quantity"], "min_stock": i["min_stock_level"]}
                for i in inv
            ]

    return ctx
