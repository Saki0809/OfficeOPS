from fastapi import APIRouter, Depends, HTTPException, status

from app.middleware.auth import create_access_token, get_current_user
from app.schemas.models import AuthUser, LoginRequest, ProfileUpdateRequest
from app.services.db_service import db_service

router = APIRouter(prefix="/api/auth", tags=["Auth"])


@router.get("/demo-accounts")
def list_demo_accounts():
    """Return seeded demo accounts and departments for login and account switching."""
    profiles = db_service.list_rows("profiles", order_by="role")
    departments = db_service.list_rows("departments", order_by="name")
    return {
        "accounts": [
            {
                "email": p["email"],
                "full_name": p["full_name"],
                "role": p["role"],
                "avatar_initials": p.get("avatar_initials"),
                "preferred_language": p.get("preferred_language", "auto"),
            }
            for p in profiles
        ],
        "departments": [
            {"id": d["id"], "name": d["name"], "code": d["code"]}
            for d in departments
        ],
        "data_mode": db_service.mode,
    }


def _infer_role_from_department(dept_code: str, designation: str) -> str:
    code = (dept_code or "").upper()
    desig = (designation or "").lower()
    if code == "HR" or "hr" in desig or "human resource" in desig:
        return "hr"
    if code == "ADM" or "admin" in desig or "vp operations" in desig:
        return "admin"
    if code == "IT" or "technician" in desig or "it support" in desig:
        return "technician"
    return "employee"


@router.post("/login")
def login(payload: LoginRequest):
    email = payload.email.lower().strip()
    if not email or "@" not in email:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Please enter a valid work email.")

    profile = db_service.get_one("profiles", {"email": email})
    employee = db_service.get_one("employees", {"email": email})
    dept = db_service.get_by_id("departments", payload.department_id) if payload.department_id else None

    if not profile:
        # Auto-provision a new local/demo user with their chosen department & designation
        derived_name = (payload.full_name or "").strip() or email.split("@")[0].replace(".", " ").replace("_", " ").title()
        initials = "".join(part[0] for part in derived_name.split()[:2]).upper() or "OP"
        desig = (payload.designation or "").strip() or "Team Member"
        if not dept:
            all_depts = db_service.list_rows("departments", order_by="name")
            dept = all_depts[0] if all_depts else None
        role = _infer_role_from_department(dept["code"] if dept else "", desig)

        profile = db_service.insert_row(
            "profiles",
            {
                "email": email,
                "full_name": derived_name,
                "role": role,
                "preferred_language": "auto",
                "avatar_initials": initials,
            },
        )
        emp_code = db_service.next_code("employees", "employee_code", "EMP-", 101)
        employee = db_service.insert_row(
            "employees",
            {
                "employee_code": emp_code,
                "profile_id": profile["id"],
                "full_name": derived_name,
                "email": email,
                "department_id": dept["id"] if dept else None,
                "designation": desig,
                "joining_date": db_service.list_rows("departments")[0]["created_at"][:10] if dept else "2026-12-29",
                "status": "active",
            },
        )
        db_service.log_activity(
            actor_employee_id=employee["id"],
            actor_name=derived_name,
            action_type="user_signed_in",
            entity_type="profile",
            entity_id=profile["id"],
            description=f"New workspace user {derived_name} joined {dept['name'] if dept else 'General'} as {desig} ({role}).",
        )
    else:
        if not employee:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Employee record missing.")
        # Allow existing users to update their department/designation when explicitly supplied at login
        emp_updates = {}
        if dept and dept["id"] != employee.get("department_id"):
            emp_updates["department_id"] = dept["id"]
        if payload.designation and payload.designation.strip():
            emp_updates["designation"] = payload.designation.strip()
        if payload.full_name and payload.full_name.strip():
            emp_updates["full_name"] = payload.full_name.strip()
            db_service.update_row("profiles", profile["id"], {"full_name": payload.full_name.strip()})
            profile = db_service.get_by_id("profiles", profile["id"])
        if emp_updates:
            employee = db_service.update_row("employees", employee["id"], emp_updates) or employee
        dept = db_service.get_by_id("departments", employee["department_id"]) if employee.get("department_id") else dept

    token = create_access_token(profile, employee)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "profile_id": profile["id"],
            "employee_id": employee["id"],
            "email": profile["email"],
            "full_name": profile["full_name"],
            "role": profile["role"],
            "department_id": employee.get("department_id"),
            "department_name": dept["name"] if dept else None,
            "preferred_language": profile.get("preferred_language", "auto"),
            "avatar_initials": profile.get("avatar_initials"),
        },
        "data_mode": db_service.mode,
    }


@router.get("/me")
def get_me(user: AuthUser = Depends(get_current_user)):
    employee = db_service.get_by_id("employees", user.employee_id) or {}
    my_tickets = db_service.list_rows("tickets", {"employee_id": user.employee_id})
    my_assets = db_service.list_rows("assets", {"assigned_employee_id": user.employee_id})
    return {
        "user": user.model_dump(),
        "employee": {
            "employee_code": employee.get("employee_code"),
            "designation": employee.get("designation"),
            "phone": employee.get("phone") or "",
            "location": employee.get("location") or "",
            "joining_date": employee.get("joining_date"),
            "status": employee.get("status"),
        },
        "stats": {
            "total_tickets": len(my_tickets),
            "active_tickets": sum(1 for t in my_tickets if t["status"] in ("open", "assigned", "in_progress", "waiting_for_employee")),
            "assigned_assets": len(my_assets),
        },
        "data_mode": db_service.mode,
    }


@router.post("/profile")
def update_profile(payload: ProfileUpdateRequest, user: AuthUser = Depends(get_current_user)):
    profile_updates = {}
    emp_updates = {}

    if payload.preferred_language is not None:
        profile_updates["preferred_language"] = payload.preferred_language
    if payload.full_name is not None and payload.full_name.strip():
        clean_name = payload.full_name.strip()
        profile_updates["full_name"] = clean_name
        emp_updates["full_name"] = clean_name
    if payload.avatar_initials is not None and payload.avatar_initials.strip():
        profile_updates["avatar_initials"] = payload.avatar_initials.strip().upper()[:3]
    if payload.phone is not None:
        emp_updates["phone"] = payload.phone.strip()
    if payload.location is not None:
        emp_updates["location"] = payload.location.strip()

    if profile_updates:
        db_service.update_row("profiles", user.profile_id, profile_updates)
    if emp_updates:
        db_service.update_row("employees", user.employee_id, emp_updates)

    if profile_updates or emp_updates:
        db_service.log_activity(
            actor_employee_id=user.employee_id,
            actor_name=profile_updates.get("full_name", user.full_name),
            action_type="profile_updated",
            entity_type="profile",
            entity_id=user.profile_id,
            description=f"Updated account profile ({', '.join(sorted(set(profile_updates) | set(emp_updates)))}).",
        )

    updated = db_service.get_by_id("profiles", user.profile_id)
    updated_emp = db_service.get_by_id("employees", user.employee_id)
    return {
        "ok": True,
        "profile": updated,
        "employee": {
            "employee_code": updated_emp.get("employee_code") if updated_emp else None,
            "designation": updated_emp.get("designation") if updated_emp else None,
            "phone": (updated_emp.get("phone") if updated_emp else "") or "",
            "location": (updated_emp.get("location") if updated_emp else "") or "",
            "joining_date": updated_emp.get("joining_date") if updated_emp else None,
        },
    }
