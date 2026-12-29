from fastapi import APIRouter, Depends, HTTPException

from app.middleware.auth import get_current_user, require_roles
from app.schemas.models import (
    ApprovalDecisionRequest,
    AuthUser,
    InventoryUpdateRequest,
    PurchaseRequestCreate,
)
from app.services.db_service import db_service
from app.tools import inventory_tools
from app.utils.helpers import utcnow_iso

router = APIRouter(prefix="/api/inventory", tags=["Inventory & Procurement"])


@router.get("")
def list_inventory(user: AuthUser = Depends(get_current_user)):
    inv = inventory_tools.check_inventory()["items"]
    purchase_requests = db_service.list_rows("purchase_requests", order_by="created_at", desc=True)
    approvals = db_service.list_rows("approval_requests", order_by="created_at", desc=True)
    return {
        "inventory": inv,
        "purchase_requests": purchase_requests,
        "approvals": approvals,
    }


@router.patch("/{item_id}")
def update_inventory(
    item_id: str,
    payload: InventoryUpdateRequest,
    user: AuthUser = Depends(require_roles("admin", "technician")),
):
    res = inventory_tools.update_inventory(user, item_id, payload.quantity, payload.min_stock_level)
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error"))
    return res


@router.post("/purchase-request", status_code=201)
def create_purchase_request(payload: PurchaseRequestCreate, user: AuthUser = Depends(get_current_user)):
    res = inventory_tools.create_purchase_request(
        user=user,
        item_name=payload.item_name,
        category=payload.category,
        quantity=payload.quantity,
        reason=payload.reason,
        estimated_cost_inr=payload.estimated_cost_inr,
        inventory_item_id=payload.inventory_item_id,
    )
    if not res.get("ok"):
        raise HTTPException(status_code=403, detail=res.get("error"))
    return res


@router.post("/approvals/{approval_id}/decide")
def decide_approval(
    approval_id: str,
    payload: ApprovalDecisionRequest,
    user: AuthUser = Depends(require_roles("admin")),
):
    req = db_service.get_by_id("approval_requests", approval_id)
    if not req:
        raise HTTPException(status_code=404, detail="Approval request not found")
    updated = db_service.update_row(
        "approval_requests",
        approval_id,
        {
            "status": payload.decision,
            "decided_by_employee_id": user.employee_id,
            "decision_notes": payload.notes,
            "decided_at": utcnow_iso(),
        },
    )
    if req.get("entity_type") == "purchase_request" and req.get("entity_id"):
        db_service.update_row(
            "purchase_requests",
            req["entity_id"],
            {"status": "approved" if payload.decision == "approved" else "rejected"},
        )
    db_service.log_activity(
        actor_employee_id=user.employee_id,
        actor_name=user.full_name,
        action_type=f"approval_{payload.decision}",
        entity_type="approval",
        entity_id=approval_id,
        description=f"{payload.decision.title()} {req['title']}.",
    )
    return {"ok": True, "approval": updated}
