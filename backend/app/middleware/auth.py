"""Authentication & Role-Based Authorization Middleware."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Callable

import jwt
from fastapi import Depends, HTTPException, Header, status

from app.config import get_settings
from app.schemas.models import AuthUser
from app.services.db_service import db_service


def create_access_token(profile: dict, employee: dict) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": profile["id"],
        "email": profile["email"],
        "role": profile["role"],
        "employee_id": employee["id"],
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=24)).timestamp()),
        "iss": "officeops-ai",
    }
    return jwt.encode(payload, settings.auth_secret, algorithm="HS256")


def _build_auth_user_by_email(email: str) -> AuthUser:
    profile = db_service.get_one("profiles", {"email": email.lower().strip()})
    if not profile:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account not found.")
    employee = db_service.get_one("employees", {"email": profile["email"]})
    if not employee:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Employee profile not linked.")
    dept = db_service.get_by_id("departments", employee["department_id"]) if employee.get("department_id") else None
    return AuthUser(
        profile_id=profile["id"],
        employee_id=employee["id"],
        email=profile["email"],
        full_name=profile["full_name"],
        role=profile["role"],
        department_id=employee.get("department_id"),
        department_name=dept["name"] if dept else None,
        preferred_language=profile.get("preferred_language", "auto"),
        avatar_initials=profile.get("avatar_initials") or "".join(p[0] for p in profile["full_name"].split()[:2]).upper(),
    )


def get_current_user(authorization: str | None = Header(default=None)) -> AuthUser:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer authentication token.",
        )
    token = authorization.split(" ", 1)[1].strip()
    settings = get_settings()

    # Try OfficeOps local JWT first
    try:
        payload = jwt.decode(token, settings.auth_secret, algorithms=["HS256"])
        email = payload.get("email")
        if email:
            return _build_auth_user_by_email(email)
    except jwt.PyJWTError:
        pass

    # If Supabase Auth is configured, verify token via Supabase SDK
    if settings.is_supabase_configured and db_service.supabase is not None:
        try:
            user_resp = db_service.supabase.auth.get_user(token)
            if user_resp and user_resp.user and user_resp.user.email:
                return _build_auth_user_by_email(user_resp.user.email)
        except Exception:
            pass

    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token.")


def require_roles(*allowed_roles: str) -> Callable:
    def dependency(user: AuthUser = Depends(get_current_user)) -> AuthUser:
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission denied. Required role: {', '.join(allowed_roles)}. Your role: {user.role}.",
            )
        return user

    return dependency
