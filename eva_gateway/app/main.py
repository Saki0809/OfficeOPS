"""
Isolated FastAPI Integration Gateway for Sarvam EVA -> Gemini Supervisor.

Exposes ONLY:
  - GET  /health
  - POST /api/eva/supervisor  (protected by X-OfficeOps-Token)

Run on port 8002 so ngrok/tunnel exposes ONLY this endpoint — never the main
backend (:8000), database APIs, or the Gemini Supervisor (:8001).
"""

from __future__ import annotations

import hmac
import logging
import threading
import time
from collections import defaultdict, deque

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Request, status

from app.config import Settings, get_settings
from app.schemas import EvaSupervisorRequest, EvaSupervisorResponse, HealthResponse

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("officeops.eva_gateway")

# Simple thread-safe sliding-window rate limiter (per client IP)
_RATE_LOCK = threading.Lock()
_REQUEST_LOG: dict[str, deque[float]] = defaultdict(deque)


def reset_rate_limiter() -> None:
    with _RATE_LOCK:
        _REQUEST_LOG.clear()


def verify_integration_token(
    x_officeops_token: str | None = Header(default=None, alias="X-OfficeOps-Token"),
    settings: Settings = Depends(get_settings),
) -> None:
    expected = (settings.eva_gateway_token or "").strip()
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Gateway integration token is not configured on the server.",
        )
    if not x_officeops_token or not hmac.compare_digest(x_officeops_token.strip(), expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized: missing or invalid X-OfficeOps-Token header.",
        )


def enforce_rate_limit(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> None:
    client_ip = (
        request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        or (request.client.host if request.client else "unknown")
    )
    now = time.monotonic()
    window = 60.0
    limit = settings.rate_limit_per_minute

    with _RATE_LOCK:
        bucket = _REQUEST_LOG[client_ip]
        while bucket and now - bucket[0] > window:
            bucket.popleft()
        if len(bucket) >= limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please try again shortly.",
                headers={"Retry-After": "60"},
            )
        bucket.append(now)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        # Disable interactive docs/schema routes on the publicly tunneled gateway surface
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        description=(
            "Dedicated authenticated gateway bridging Sarvam EVA managed voice agent "
            "to the internal OfficeOps Gemini Supervisor. Only this endpoint should "
            "be exposed via ngrok/tunnel."
        ),
    )

    @app.get("/health", response_model=HealthResponse, tags=["Health"])
    async def health(cfg: Settings = Depends(get_settings)) -> HealthResponse:
        return HealthResponse(
            service=cfg.app_name,
            version=cfg.app_version,
            token_configured=bool(cfg.eva_gateway_token.strip()),
        )

    @app.post(
        "/api/eva/supervisor",
        response_model=EvaSupervisorResponse,
        tags=["EVA Integration"],
        summary="Forward validated EVA voice turn to the internal Gemini Supervisor",
    )
    async def eva_to_supervisor(
        payload: EvaSupervisorRequest,
        _auth: None = Depends(verify_integration_token),
        _rl: None = Depends(enforce_rate_limit),
        cfg: Settings = Depends(get_settings),
    ) -> EvaSupervisorResponse:
        # Enforce explicit hackathon demo employee allowlist.
        # NOTE: In production, derive employee identity from a verified auth session instead.
        if payload.employee_id.upper() not in cfg.allowlist_set:
            logger.warning("Rejected non-allowlisted employee_id=%s", payload.employee_id)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Employee ID is not permitted on this demo gateway.",
            )

        forward_body = {
            "employee_id": payload.employee_id,
            "session_id": payload.session_id,
            "message": payload.message,
            "language": payload.language.value,
            "channel": payload.channel.value,
        }

        # Intentionally NO auto-retry on POST to prevent duplicate ticket/write execution.
        try:
            async with httpx.AsyncClient(timeout=cfg.supervisor_timeout_seconds) as client:
                resp = await client.post(
                    cfg.supervisor_chat_url,
                    json=forward_body,
                    headers={"Content-Type": "application/json", "Accept": "application/json"},
                )
        except httpx.TimeoutException:
            logger.error("Supervisor timeout for session_id=%s", payload.session_id)
            raise HTTPException(
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                detail="Supervisor did not respond in time. Do not assume the action completed.",
            )
        except httpx.RequestError as exc:
            logger.error("Supervisor unreachable (%s)", exc.__class__.__name__)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Internal supervisor service is currently unavailable.",
            )

        if resp.status_code >= 400:
            logger.error("Supervisor returned HTTP %s for session_id=%s", resp.status_code, payload.session_id)
            detail = "Supervisor rejected or failed to process the request."
            try:
                err_json = resp.json()
                if isinstance(err_json, dict) and err_json.get("detail"):
                    detail = str(err_json["detail"])[:240]
            except ValueError:
                pass
            raise HTTPException(status_code=resp.status_code, detail=detail)

        try:
            data = resp.json()
            return EvaSupervisorResponse(
                session_id=str(data["session_id"]),
                reply=str(data["reply"]),
                domain=str(data.get("domain", "general")),
                language=str(data.get("language", payload.language.value)),
                actions=data.get("actions") or [],
                requires_confirmation=bool(data.get("requires_confirmation", False)),
            )
        except Exception as exc:
            logger.error("Malformed supervisor response (%s)", exc.__class__.__name__)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Supervisor returned an invalid response payload.",
            )

    return app


app = create_app()
