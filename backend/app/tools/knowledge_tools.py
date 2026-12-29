"""Company Knowledge & General Tools."""

from __future__ import annotations

from typing import Any
from app.schemas.models import AuthUser
from app.services.db_service import db_service


def search_company_knowledge(query: str, category: str | None = None) -> dict[str, Any]:
    results = db_service.search_knowledge(query, category=category)
    return {"ok": True, "count": len(results), "entries": results[:5]}


def get_company_policy(topic: str) -> dict[str, Any]:
    return search_company_knowledge(topic)


def get_department_information(name: str | None = None) -> dict[str, Any]:
    depts = db_service.list_rows("departments", order_by="name")
    if name:
        q = name.lower().strip()
        depts = [d for d in depts if q in d["name"].lower() or q in d["code"].lower()]
    return {"ok": True, "departments": depts}


def get_employee_profile(user: AuthUser) -> dict[str, Any]:
    emp = db_service.get_by_id("employees", user.employee_id)
    return {"ok": True, "profile": user.model_dump(), "employee": emp}


def get_recent_activities(user: AuthUser, limit: int = 10) -> dict[str, Any]:
    logs = db_service.list_rows("activity_logs", order_by="created_at", desc=True)
    if user.role == "employee":
        logs = [l for l in logs if l.get("actor_employee_id") == user.employee_id]
    return {"ok": True, "activities": logs[:limit]}
