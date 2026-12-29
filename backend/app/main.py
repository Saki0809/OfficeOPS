import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import assets, auth, dashboard, devices, handover, hr, inventory, knowledge, sarvam_proxy, supervisor_bridge, tickets, voice
from app.config import get_settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

settings = get_settings()

app = FastAPI(
    title="OfficeOps AI API",
    description="Voice-First Agentic AI Enterprise Operations Platform (Sarvam AI + Supabase/SQLite)",
    version="1.0.0",
)

allowed_origins = [
    settings.frontend_url,
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(dict.fromkeys(allowed_origins)),
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(voice.router)
app.include_router(tickets.router)
app.include_router(assets.router)
app.include_router(inventory.router)
app.include_router(hr.router)
app.include_router(devices.router)
app.include_router(dashboard.router)
app.include_router(knowledge.router)
app.include_router(supervisor_bridge.router)
app.include_router(handover.router)
app.include_router(sarvam_proxy.router)


@app.get("/")
def root():
    return {
        "service": "OfficeOps AI Backend",
        "tagline": "One Voice. Every Department. One Intelligent Workplace.",
        "docs": "/docs",
        "status": "healthy",
    }
