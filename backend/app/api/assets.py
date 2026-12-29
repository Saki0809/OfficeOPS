from fastapi import APIRouter, Depends, HTTPException, Query

from app.middleware.auth import get_current_user, require_roles
from app.schemas.models import (
    AssetAllocateRequest,
    AssetCreateRequest,
    AssetReturnRequest,
    AssetUpdateRequest,
    AuthUser,
)
from app.services.db_service import db_service
from app.tools import asset_tools

router = APIRouter(prefix="/api/assets", tags=["Assets"])


@router.get("")
def list_assets(
    category: str | None = Query(default=None),
    status: str | None = Query(default=None),
    search: str | None = Query(default=None),
    user: AuthUser = Depends(get_current_user),
):
    assets = db_service.get_enriched_assets(category=category, status=status)
    if user.role == "employee":
        assets = [a for a in assets if a.get("assigned_employee_id") == user.employee_id or a["status"] == "available"]
    if search:
        q = search.lower().strip()
        assets = [
            a for a in assets
            if q in a["asset_tag"].lower()
            or q in a["name"].lower()
            or q in (a.get("serial_number") or "").lower()
            or q in (a.get("assigned_employee_name") or "").lower()
        ]
    allocations = db_service.list_rows("asset_allocations", order_by="created_at", desc=True)
    return {"assets": assets, "allocations": allocations[:25]}


@router.post("", status_code=201)
def create_asset(payload: AssetCreateRequest, user: AuthUser = Depends(require_roles("admin", "technician"))):
    asset = db_service.insert_row("assets", {**payload.model_dump(), "status": "available"})
    db_service.log_activity(
        actor_employee_id=user.employee_id,
        actor_name=user.full_name,
        action_type="asset_added",
        entity_type="asset",
        entity_id=asset["asset_tag"],
        description=f"Added new asset {asset['name']} ({asset['asset_tag']}).",
    )
    return {"ok": True, "asset": asset}


@router.patch("/{asset_id}")
def update_asset(asset_id: str, payload: AssetUpdateRequest, user: AuthUser = Depends(require_roles("admin", "technician"))):
    updates = {k: v for k, v in payload.model_dump().items() if v is not None}
    updated = db_service.update_row("assets", asset_id, updates)
    if not updated:
        raise HTTPException(status_code=404, detail="Asset not found")
    return {"ok": True, "asset": updated}


@router.post("/allocate")
def allocate_asset(payload: AssetAllocateRequest, user: AuthUser = Depends(get_current_user)):
    res = asset_tools.allocate_asset(
        user=user,
        asset_id=payload.asset_id,
        target_employee_id=payload.employee_id,
        notes=payload.notes,
    )
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error"))
    return res


@router.post("/return")
def return_asset(payload: AssetReturnRequest, user: AuthUser = Depends(get_current_user)):
    res = asset_tools.return_asset(user=user, asset_id=payload.asset_id, notes=payload.notes)
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error"))
    return res
