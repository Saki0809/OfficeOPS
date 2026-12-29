"""
Secure Server-Side Proxy for Sarvam Managed Voice Agent (EVA-OfficeOps v1).

The browser SDK (`@sarvam/voice-agents-sdk/browser`) calls:
  GET {baseUrl}orgs/{org_id}/workspaces/{workspace_id}/apps/{app_id}/url?interaction_type=call

This proxy keeps `SARVAM_API_KEY` strictly on the server, injects `X-API-Key`,
validates the requested org/workspace/app allowlist, and returns only the
short-lived signed WebSocket URL (`url`, `expires_at`, `reference_id`).
"""

from __future__ import annotations

import logging

import httpx
from fastapi import APIRouter, HTTPException, Query, status

from app.config import get_settings

logger = logging.getLogger("officeops.sarvam_proxy")

router = APIRouter(prefix="/api/sarvam", tags=["Sarvam Voice Proxy"])

# Allowlist the exact EVA-OfficeOps v1 agent identifiers to prevent open-proxy misuse
ALLOWED_ORG_ID = "01a2b7dd-c85e-790e-b227-d376004341e3"
ALLOWED_WORKSPACE_ID = "01a2b7dd-c864-7227-b38d-127bd23ec788"
ALLOWED_APP_ID = "Eva-officeo-613feb66-b5e3"
SARVAM_RUNTIME_BASE = "https://apps.sarvam.ai/api/app-runtime"


@router.get("/status")
def sarvam_proxy_status():
    settings = get_settings()
    return {
        "configured": settings.is_sarvam_configured,
        "app_id": ALLOWED_APP_ID,
    }


@router.get("/orgs/{org_id}/workspaces/{workspace_id}/apps/{app_id}/url")
async def get_signed_voice_url(
    org_id: str,
    workspace_id: str,
    app_id: str,
    interaction_type: str = Query(default="call"),
    version: str | None = Query(default=None),
):
    settings = get_settings()
    if not settings.is_sarvam_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="SARVAM_API_KEY is not configured on the backend server.",
        )

    if org_id != ALLOWED_ORG_ID or workspace_id != ALLOWED_WORKSPACE_ID or app_id != ALLOWED_APP_ID:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Requested Sarvam app is not allowlisted for this server.",
        )

    params: dict[str, str] = {"interaction_type": interaction_type}
    if version is not None:
        params["version"] = version

    target_url = f"{SARVAM_RUNTIME_BASE}/orgs/{org_id}/workspaces/{workspace_id}/apps/{app_id}/url"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                target_url,
                params=params,
                headers={"X-API-Key": settings.sarvam_api_key.strip()},
            )
        if resp.status_code >= 400:
            logger.error("Sarvam signed URL error %s", resp.status_code)
            raise HTTPException(
                status_code=resp.status_code,
                detail=f"Sarvam runtime rejected request ({resp.status_code}).",
            )
        return resp.json()
    except httpx.RequestError as exc:
        logger.warning("Sarvam signed URL network error (%s)", exc.__class__.__name__)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not reach Sarvam runtime service.",
        ) from exc
