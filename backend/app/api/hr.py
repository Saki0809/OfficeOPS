from fastapi import APIRouter, Depends, HTTPException, Query

from app.middleware.auth import get_current_user, require_roles
from app.schemas.models import (
    AuthUser,
    EmployeeCreateRequest,
    OnboardingCreateRequest,
    OnboardingTaskUpdateRequest,
    SoftwareAccessCreateRequest,
)
from app.services.db_service import db_service
from app.tools import hr_tools
from app.utils.helpers import utcnow_iso

router = APIRouter(prefix="/api", tags=["HR & Onboarding"])


@router.get("/employees")
def list_employees(search: str | None = Query(default=None), user: AuthUser = Depends(get_current_user)):
    employees = db_service.get_enriched_employees()
    if user.role == "employee":
        employees = [e for e in employees if e["id"] == user.employee_id]
    if search:
        q = search.lower().strip()
        employees = [
            e for e in employees
            if q in e["full_name"].lower()
            or q in e["email"].lower()
            or q in (e.get("department_name") or "").lower()
            or q in (e.get("designation") or "").lower()
        ]
    departments = db_service.list_rows("departments", order_by="name")
    return {"employees": employees, "departments": departments}


@router.post("/employees", status_code=201)
def create_employee(payload: EmployeeCreateRequest, user: AuthUser = Depends(require_roles("hr", "admin"))):
    emp_code = db_service.next_code("employees", "employee_code", "EMP-", 101)
    emp = db_service.insert_row(
        "employees",
        {
            "employee_code": emp_code,
            "full_name": payload.full_name,
            "email": payload.email.lower().strip(),
            "department_id": payload.department_id,
            "designation": payload.designation,
            "joining_date": payload.joining_date or utcnow_iso()[:10],
            "phone": payload.phone,
            "location": payload.location,
            "status": "active",
        },
    )
    db_service.log_activity(
        actor_employee_id=user.employee_id,
        actor_name=user.full_name,
        action_type="employee_added",
        entity_type="employee",
        entity_id=emp_code,
        description=f"Added employee {payload.full_name} ({payload.designation}).",
    )
    return {"ok": True, "employee": emp}


@router.get("/onboarding")
def list_onboarding(user: AuthUser = Depends(require_roles("hr", "admin"))):
    records = db_service.get_enriched_onboarding()
    software_reqs = db_service.list_rows("software_access_requests", order_by="requested_at", desc=True)
    return {"onboarding": records, "software_requests": software_reqs}


@router.post("/onboarding", status_code=201)
def create_onboarding(payload: OnboardingCreateRequest, user: AuthUser = Depends(require_roles("hr", "admin"))):
    res = hr_tools.create_onboarding(
        user=user,
        count=payload.count,
        role_title=payload.role_title,
        department_name=payload.department_name,
        joining_date=payload.joining_date,
        candidate_names=payload.candidate_names,
        software_list=payload.software_list,
        notes=payload.notes,
    )
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error"))
    return res


@router.patch("/onboarding/tasks/{task_id}")
def update_task(task_id: str, payload: OnboardingTaskUpdateRequest, user: AuthUser = Depends(require_roles("hr", "admin"))):
    res = hr_tools.update_onboarding_task(user, task_id, payload.status, payload.notes)
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error"))
    return res


@router.post("/software-access", status_code=201)
def request_software_access(payload: SoftwareAccessCreateRequest, user: AuthUser = Depends(get_current_user)):
    return hr_tools.create_software_access_request(
        user=user,
        software_name=payload.software_name,
        access_level=payload.access_level,
        justification=payload.justification,
        onboarding_id=payload.onboarding_id,
    )
