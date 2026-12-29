from fastapi import APIRouter, Depends, HTTPException

from app.middleware.auth import get_current_user, require_roles
from app.schemas.models import AuthUser, KnowledgeCreateRequest, KnowledgeSearchRequest
from app.services.db_service import db_service

router = APIRouter(prefix="/api/knowledge", tags=["Company Knowledge"])


@router.get("")
def list_knowledge(user: AuthUser = Depends(get_current_user)):
    entries = db_service.list_rows("company_knowledge", order_by="updated_at", desc=True)
    return {"entries": entries}


@router.post("", status_code=201)
def create_knowledge(payload: KnowledgeCreateRequest, user: AuthUser = Depends(require_roles("admin", "hr"))):
    entry = db_service.insert_row(
        "company_knowledge",
        {
            **payload.model_dump(),
            "is_published": True,
            "updated_by_name": user.full_name,
        },
    )
    db_service.log_activity(
        actor_employee_id=user.employee_id,
        actor_name=user.full_name,
        action_type="knowledge_created",
        entity_type="knowledge",
        entity_id=entry["id"],
        description=f"Published knowledge article: {payload.title}.",
    )
    return {"ok": True, "entry": entry}


@router.patch("/{entry_id}")
def update_knowledge(entry_id: str, payload: KnowledgeCreateRequest, user: AuthUser = Depends(require_roles("admin", "hr"))):
    updated = db_service.update_row(
        "company_knowledge",
        entry_id,
        {**payload.model_dump(), "updated_by_name": user.full_name},
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Knowledge entry not found")
    return {"ok": True, "entry": updated}


@router.post("/search")
def search_knowledge(payload: KnowledgeSearchRequest, user: AuthUser = Depends(get_current_user)):
    results = db_service.search_knowledge(payload.query, category=payload.category)
    return {"entries": results}
