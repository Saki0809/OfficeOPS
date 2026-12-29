from fastapi import APIRouter, Depends, Header, HTTPException, status

from app.config import get_settings
from app.middleware.auth import get_current_user
from app.schemas.models import AuthUser, HeartbeatRequest
from app.services.db_service import db_service

router = APIRouter(prefix="/api/devices", tags=["Device Monitoring"])


@router.get("")
def list_devices(user: AuthUser = Depends(get_current_user)):
    settings = get_settings()
    devices = db_service.get_enriched_devices()
    if user.role == "employee":
        devices = [d for d in devices if d.get("assigned_employee_id") == user.employee_id]
    return {
        "devices": devices,
        "thresholds": {
            "offline_seconds": settings.device_offline_seconds,
            "cpu_warning": settings.device_cpu_warning,
            "cpu_critical": settings.device_cpu_critical,
            "ram_warning": settings.device_ram_warning,
            "ram_critical": settings.device_ram_critical,
            "disk_warning": settings.device_disk_warning,
            "disk_critical": settings.device_disk_critical,
        },
    }


@router.post("/heartbeat")
def ingest_heartbeat(
    payload: HeartbeatRequest,
    x_device_key: str | None = Header(default=None),
):
    """Ingest real device telemetry heartbeat from monitoring/device_monitor.py."""
    settings = get_settings()
    if settings.device_monitor_api_key and x_device_key != settings.device_monitor_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-Device-Key header.",
        )
    device = db_service.record_heartbeat(payload.model_dump())
    return {
        "ok": True,
        "device_id": device["id"],
        "device_identifier": device["device_identifier"],
        "health_status": device["health_status"],
        "last_heartbeat": device["last_heartbeat"],
    }


@router.get("/{device_id}/health")
def get_device_health_detail(device_id: str, user: AuthUser = Depends(get_current_user)):
    devices = db_service.get_enriched_devices()
    dev = next((d for d in devices if d["id"] == device_id or d["device_identifier"] == device_id), None)
    if not dev:
        raise HTTPException(status_code=404, detail="Device not found")
    if user.role == "employee" and dev.get("assigned_employee_id") != user.employee_id:
        raise HTTPException(status_code=403, detail="Access denied")
    heartbeats = db_service.list_rows("device_heartbeats", {"device_id": dev["id"]}, order_by="recorded_at", desc=True)
    return {"device": dev, "heartbeats": heartbeats[:30]}
