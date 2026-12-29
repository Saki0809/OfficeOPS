from fastapi import APIRouter, Depends, HTTPException, Query

from app.agents.supervisor import supervisor_agent
from app.config import get_settings
from app.middleware.auth import get_current_user, require_roles
from app.schemas.models import AuthUser
from app.services.db_service import db_service
from app.services.sarvam_service import sarvam_service

router = APIRouter(prefix="/api", tags=["Dashboard & System"])


@router.get("/dashboard/overview")
def dashboard_overview(user: AuthUser = Depends(get_current_user)):
    overview = db_service.get_dashboard_overview()
    overview["provider_mode"] = supervisor_agent.active_llm_mode()
    overview["voice_provider_mode"] = sarvam_service.provider_mode
    return overview


@router.get("/dashboard/analytics")
def dashboard_analytics(user: AuthUser = Depends(get_current_user)):
    return db_service.get_dashboard_analytics()


@router.get("/dashboard/activity")
def dashboard_activity(limit: int = Query(default=30, ge=1, le=100), user: AuthUser = Depends(get_current_user)):
    logs = db_service.list_rows("activity_logs", order_by="created_at", desc=True)
    return {"activities": logs[:limit]}


@router.get("/notifications")
def list_notifications(user: AuthUser = Depends(get_current_user)):
    all_notes = db_service.list_rows("notifications", order_by="created_at", desc=True)
    filtered = [
        n for n in all_notes
        if user.role == "admin"
        or n.get("employee_id") == user.employee_id
        or n.get("target_role") == user.role
    ]
    return {"notifications": filtered[:40], "unread_count": sum(1 for n in filtered if not n.get("is_read"))}


@router.post("/notifications/{notification_id}/read")
def mark_notification_read(notification_id: str, user: AuthUser = Depends(get_current_user)):
    updated = db_service.update_row("notifications", notification_id, {"is_read": True})
    return {"ok": True, "notification": updated}


@router.get("/system/status")
def system_status():
    settings = get_settings()
    llm_mode = supervisor_agent.active_llm_mode()
    return {
        "app": "OfficeOps AI",
        "version": "1.0.0",
        "data_mode": db_service.mode,
        "provider_mode": llm_mode,
        "llm_provider_mode": llm_mode,
        "supervisor_model": supervisor_agent.active_supervisor_model(),
        "voice_provider_mode": sarvam_service.provider_mode,
        "sarvam_models": {
            "stt": settings.sarvam_stt_model,
            "llm": settings.sarvam_llm_model,
            "tts": settings.sarvam_tts_model,
        },
        "gemini_model": settings.gemini_model,
        "device_offline_seconds": settings.device_offline_seconds,
        "device_key_required": bool(settings.device_monitor_api_key),
    }


@router.post("/system/reset-demo")
def reset_demo_data(user: AuthUser = Depends(require_roles("admin"))):
    """Reset Local SQLite demo database back to clean seed state (admin & local_dev only)."""
    if db_service.mode != "local_dev" or db_service.local is None:
        raise HTTPException(
            status_code=400,
            detail="Demo reset is only allowed in local_dev SQLite mode.",
        )
    db_service.local.reset_demo_data()
    return {"ok": True, "message": "Demo data reset to fresh seed state."}
