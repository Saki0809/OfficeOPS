"""Inventory & Procurement Agent Tools."""

from __future__ import annotations

from typing import Any
from app.schemas.models import AuthUser
from app.services.db_service import db_service


def check_inventory(category_or_query: str | None = None) -> dict[str, Any]:
    items = db_service.list_rows("inventory", order_by="item_name")
    if category_or_query:
        q = category_or_query.lower().strip()
        singular = q.rstrip("s")
        matched = [
            i for i in items
            if singular in i["category"].lower()
            or singular in i["item_name"].lower()
            or q in i["sku"].lower()
        ]
        items = matched
    enriched = [
        {**i, "is_low_stock": i["quantity"] <= i["min_stock_level"]}
        for i in items
    ]
    return {"ok": True, "count": len(enriched), "items": enriched}


def get_low_stock_items() -> dict[str, Any]:
    items = db_service.list_rows("inventory", order_by="quantity")
    low = [{**i, "is_low_stock": True} for i in items if i["quantity"] <= i["min_stock_level"]]
    return {"ok": True, "count": len(low), "items": low}


def update_inventory(user: AuthUser, item_id: str, quantity: int, min_stock_level: int | None = None) -> dict[str, Any]:
    if user.role not in ("admin", "technician"):
        return {"ok": False, "error": "Only Admin or IT staff can update inventory quantities."}
    if quantity < 0:
        return {"ok": False, "error": "Inventory quantity cannot be negative."}
    item = db_service.get_by_id("inventory", item_id)
    if not item:
        return {"ok": False, "error": "Inventory item not found."}
    payload: dict[str, Any] = {"quantity": quantity}
    if min_stock_level is not None:
        payload["min_stock_level"] = min_stock_level
    updated = db_service.update_row("inventory", item_id, payload)
    db_service.log_activity(
        actor_employee_id=user.employee_id,
        actor_name=user.full_name,
        action_type="inventory_updated",
        entity_type="inventory",
        entity_id=item["sku"],
        description=f"Updated {item['item_name']} stock from {item['quantity']} to {quantity} {item['unit']}.",
    )
    if quantity <= (min_stock_level if min_stock_level is not None else item["min_stock_level"]):
        db_service.create_notification(
            title=f"Low stock alert: {item['item_name']}",
            message=f"Remaining quantity is {quantity} {item['unit']}.",
            severity="warning",
            category="inventory",
            target_role="admin",
            link_path="/inventory",
        )
    return {"ok": True, "item": updated}


def create_purchase_request(
    user: AuthUser,
    item_name: str,
    quantity: int,
    reason: str,
    category: str = "laptop",
    estimated_cost_inr: float = 0.0,
    inventory_item_id: str | None = None,
) -> dict[str, Any]:
    if user.role not in ("admin", "hr", "technician"):
        return {"ok": False, "error": "Purchase requests require HR, IT Technician, or Admin role."}
    if quantity <= 0:
        return {"ok": False, "error": "Quantity must be greater than zero."}

    # Look up unit cost from inventory if not provided
    if not inventory_item_id:
        matches = check_inventory(category).get("items", [])
        if matches:
            inventory_item_id = matches[0]["id"]
            if estimated_cost_inr <= 0:
                estimated_cost_inr = float(matches[0].get("unit_cost_inr") or 0) * quantity

    pr_number = db_service.next_code("purchase_requests", "pr_number", "PR-", 1001)
    pr = db_service.insert_row(
        "purchase_requests",
        {
            "pr_number": pr_number,
            "inventory_item_id": inventory_item_id,
            "item_name": item_name,
            "category": category,
            "quantity": quantity,
            "estimated_cost_inr": estimated_cost_inr,
            "reason": reason,
            "requested_by_employee_id": user.employee_id,
            "status": "pending_approval",
        },
    )

    db_service.insert_row(
        "approval_requests",
        {
            "request_type": "purchase_request",
            "entity_type": "purchase_request",
            "entity_id": pr["id"],
            "title": f"Purchase Request {pr_number}: {quantity}x {item_name}",
            "summary": reason,
            "payload": {"pr_number": pr_number, "quantity": quantity, "estimated_cost_inr": estimated_cost_inr},
            "requested_by_employee_id": user.employee_id,
            "status": "pending",
        },
    )

    db_service.log_activity(
        actor_employee_id=user.employee_id,
        actor_name=user.full_name,
        action_type="purchase_request_created",
        entity_type="purchase_request",
        entity_id=pr_number,
        description=f"Created purchase request {pr_number} for {quantity}x {item_name}. Reason: {reason}",
    )
    db_service.create_notification(
        title=f"Approval needed: {pr_number}",
        message=f"{user.full_name} requested {quantity}x {item_name}.",
        severity="warning",
        category="approval",
        target_role="admin",
        link_path="/inventory",
    )
    return {"ok": True, "purchase_request": pr}
