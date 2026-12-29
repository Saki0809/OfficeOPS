"""FastAPI entrypoint for the OfficeOps AI Supervisor Agent service.

NOTE: Session history and pending confirmations are stored in memory inside a
single process. Run uvicorn with `--workers 1` for hackathon deployments.
"""

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.agent import GeminiNotConfiguredError, GeminiUpstreamError, SupervisorAgent
from app.config import get_settings
from app.schemas import (
    ChatRequest,
    ChatResponse,
    ErrorResponse,
    HealthResponse,
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Startup and shutdown hooks for the service."""
    settings = get_settings()
    logger.info(
        "Starting %s v%s (env=%s, model=%s, mock_backend=%s, gemini_configured=%s)",
        settings.app_name,
        settings.app_version,
        settings.app_env,
        settings.gemini_model,
        settings.use_mock_backend,
        bool(settings.gemini_api_key),
    )
    yield
    logger.info("Shutting down %s", settings.app_name)


def create_app(*, agent: SupervisorAgent | None = None) -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Standalone Supervisor Agent service for OfficeOps AI. "
            "Routes employee requests in **English**, **Telugu**, and **Tenglish** "
            "across **IT Support**, **HR**, **Asset Management**, and **Inventory** "
            "via Gemini function calling and the backend FastAPI service.\n\n"
            "**Deployment note:** Sessions and pending confirmations are stored in-memory; "
            "run with a single uvicorn worker (`--workers 1`)."
        ),
        openapi_tags=[
            {"name": "Health", "description": "Service liveness and configuration status."},
            {"name": "Agent", "description": "Supervisor Agent conversational endpoint."},
        ],
        lifespan=lifespan,
    )
    app.state.agent = agent or SupervisorAgent(settings=settings)

    allow_credentials = "*" not in settings.cors_origins
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=allow_credentials,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "Accept"],
    )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _: Request, exc: RequestValidationError
    ) -> JSONResponse:
        errors = [
            {
                "loc": list(err.get("loc", ())),
                "msg": err.get("msg", "Invalid value"),
                "type": err.get("type", "value_error"),
            }
            for err in exc.errors()
        ]
        payload = ErrorResponse(error="validation_error", detail=errors)
        return JSONResponse(
            status_code=422,
            content=payload.model_dump(),
        )

    @app.exception_handler(GeminiNotConfiguredError)
    async def gemini_not_configured_handler(
        _: Request, exc: GeminiNotConfiguredError
    ) -> JSONResponse:
        payload = ErrorResponse(error="gemini_not_configured", detail=str(exc))
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(),
        )

    @app.exception_handler(GeminiUpstreamError)
    async def gemini_upstream_error_handler(
        _: Request, exc: GeminiUpstreamError
    ) -> JSONResponse:
        payload = ErrorResponse(error="gemini_error", detail=str(exc))
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY,
            content=payload.model_dump(),
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        # Log only non-sensitive metadata (no request payload, headers, or secret strings).
        logger.error(
            "Unhandled error on %s %s (%s)",
            request.method,
            request.url.path,
            exc.__class__.__name__,
        )
        payload = ErrorResponse(
            error="internal_server_error",
            detail="An unexpected error occurred. Please try again later.",
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=payload.model_dump(),
        )

    @app.get(
        "/health",
        response_model=HealthResponse,
        tags=["Health"],
        summary="Health check",
    )
    async def health_check() -> HealthResponse:
        """Return service status and non-sensitive runtime configuration flags."""
        current = get_settings()
        return HealthResponse(
            service=current.app_name,
            version=current.app_version,
            environment=current.app_env,
            use_mock_backend=current.use_mock_backend,
            gemini_configured=bool(current.gemini_api_key),
        )

    @app.post(
        "/api/agent/chat",
        response_model=ChatResponse,
        responses={
            422: {"model": ErrorResponse, "description": "Invalid request payload."},
            502: {"model": ErrorResponse, "description": "Upstream Gemini API failure."},
            503: {"model": ErrorResponse, "description": "Gemini API key is not configured."},
            500: {"model": ErrorResponse, "description": "Unexpected server error."},
        },
        tags=["Agent"],
        summary="Process an employee operations request",
    )
    async def agent_chat(request: ChatRequest) -> ChatResponse:
        """Process an employee message using Gemini function calling and backend APIs.

        Write operations always pause for explicit employee confirmation
        (`requires_confirmation=true`) and execute only after confirmation.
        """
        active_agent: SupervisorAgent = app.state.agent
        return await active_agent.handle_chat(request)

    return app


app = create_app()
