"""Asset Management Agent Tools."""

from __future__ import annotations

from typing import Any
from app.schemas.models import AuthUser
from app.services.db_service import db_service
from app.utils.helpers import utcnow_iso


def check_asset_availability(category: str = "monitor") -> dict[str, Any]:
    assets = db_service.get_enriched_assets(category=category.lower().strip(), status="available")
    return {
        "ok": True,
        "category": category.lower().strip(),
        "available_count": len(assets),
        "assets": assets,
    }


def get_employee_assets(user: AuthUser) -> dict[str, Any]:
    assets = db_service.list_rows("assets", {"assigned_employee_id": user.employee_id})
    return {"ok": True, "count": len(assets), "assets": assets}


def allocate_asset(
    user: AuthUser,
    category: str | None = None,
    asset_id: str | None = None,
    target_employee_id: str | None = None,
    notes: str = "Allocated via OfficeOps AI",
) -> dict[str, Any]:
    """Allocate an available asset using atomic DB transaction."""
    recipient_id = target_employee_id if (target_employee_id and user.role in ("admin", "hr", "technician")) else user.employee_id

    if not asset_id:
        if not category:
            return {"ok": False, "error": "Provide either asset_id or category."}
        avail = db_service.list_rows("assets", {"category": category.lower().strip(), "status": "available"})
        if not avail:
            return {"ok": False, "error": f"No available {category} assets in stock."}
        asset_id = avail[0]["id"]

    result = db_service.allocate_asset_atomic(asset_id, recipient_id, user.employee_id, notes)
    if not result.get("ok"):
        return result

    recipient = db_service.get_by_id("employees", recipient_id)
    recipient_name = recipient["full_name"] if recipient else user.full_name

    db_service.log_activity(
        actor_employee_id=user.employee_id,
        actor_name=user.full_name,
        action_type="asset_allocated",
        entity_type="asset",
        entity_id=result.get("asset_tag"),
        description=f"Allocated {result.get('asset_name')} ({result.get('asset_tag')}) to {recipient_name}.",
    )
    db_service.create_notification(
        title=f"Asset allocated: {result.get('asset_tag')}",
        message=f"{result.get('asset_name')} has been allocated to {recipient_name}.",
        severity="success",
        category="asset",
        employee_id=recipient_id,
        link_path="/assets",
    )
    return {**result, "assigned_to": recipient_name}


def return_asset(user: AuthUser, asset_id: str, notes: str = "") -> dict[str, Any]:
    asset = db_service.get_by_id("assets", asset_id)
    if not asset:
        return {"ok": False, "error": "Asset not found."}
    if user.role not in ("admin", "technician") and asset.get("assigned_employee_id") != user.employee_id:
        return {"ok": False, "error": "Not authorized to return this asset."}

    updated = db_service.update_row(
        "assets",
        asset_id,
        {"status": "available", "assigned_employee_id": None, "notes": notes or asset.get("notes")},
    )
    allocs = db_service.list_rows("asset_allocations", {"asset_id": asset_id, "status": "allocated"})
    for a in allocs:
        db_service.update_row("asset_allocations", a["id"], {"status": "returned", "returned_at": utcnow_iso()})

    # Restore inventory count if tracked
    inv_items = db_service.list_rows("inventory", {"category": asset["category"]})
    if inv_items:
        db_service.update_row("inventory", inv_items[0]["id"], {"quantity": inv_items[0]["quantity"] + 1})

    db_service.log_activity(
        actor_employee_id=user.employee_id,
        actor_name=user.full_name,
        action_type="asset_returned",
        entity_type="asset",
        entity_id=asset["asset_tag"],
        description=f"Asset {asset['name']} ({asset['asset_tag']}) returned to inventory.",
    )
    return {"ok": True, "asset": updated}


def report_damaged_asset(user: AuthUser, asset_id: str, notes: str) -> dict[str, Any]:
    asset = db_service.get_by_id("assets", asset_id)
    if not asset:
        return {"ok": False, "error": "Asset not found."}
    if user.role == "employee" and asset.get("assigned_employee_id") != user.employee_id:
        return {"ok": False, "error": "You can only report damage on your assigned asset."}
    updated = db_service.update_row("assets", asset_id, {"status": "damaged", "notes": notes})
    db_service.log_activity(
        actor_employee_id=user.employee_id,
        actor_name=user.full_name,
        action_type="asset_damaged",
        entity_type="asset",
        entity_id=asset["asset_tag"],
        description=f"Asset {asset['asset_tag']} reported damaged: {notes}",
    )
    db_service.create_notification(
        title=f"Damaged asset reported: {asset['asset_tag']}",
        message=f"{user.full_name}: {notes}",
        severity="warning",
        category="asset",
        target_role="admin",
        link_path="/assets",
    )
    return {"ok": True, "asset": updated}
