"""HR & Employee Onboarding Agent Tools."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from app.schemas.models import AuthUser
from app.services.db_service import db_service
from app.tools.inventory_tools import create_purchase_request


DEFAULT_ONBOARDING_TASKS = [
    ("account_request", "Employee account request", "IT Operations"),
    ("laptop_allocation", "Laptop allocation (16GB RAM min)", "IT Operations"),
    ("email_access", "Company email access request", "IT Operations"),
    ("software_access", "Required software access (GitHub, Jira, Slack, VPN)", "IT Security"),
    ("id_card", "ID card & building badge request", "Administration"),
    ("dept_intro", "Department introduction", "Human Resources"),
    ("orientation", "Company orientation session", "Human Resources"),
    ("asset_ack", "Asset acknowledgement signed", "Administration"),
]


def _next_monday_iso() -> str:
    today = datetime.now(timezone.utc).date()
    days_ahead = (7 - today.weekday()) % 7
    if days_ahead == 0:
        days_ahead = 7
    return (today + timedelta(days=days_ahead)).isoformat()


def get_employee_details(user: AuthUser, query: str | None = None) -> dict[str, Any]:
    employees = db_service.get_enriched_employees()
    if user.role == "employee":
        return {"ok": True, "employees": [e for e in employees if e["id"] == user.employee_id]}
    if query:
        q = query.lower().strip()
        employees = [e for e in employees if q in e["full_name"].lower() or q in e["email"].lower() or q in (e.get("designation") or "").lower()]
    return {"ok": True, "count": len(employees), "employees": employees}


def get_onboarding_status(user: AuthUser) -> dict[str, Any]:
    if user.role not in ("hr", "admin"):
        return {"ok": False, "error": "Only HR or Admin users can view onboarding records."}
    records = db_service.get_enriched_onboarding()
    return {"ok": True, "count": len(records), "onboarding": records}


def create_onboarding(
    user: AuthUser,
    count: int = 1,
    role_title: str = "Software Developer",
    department_name: str = "Engineering",
    joining_date: str | None = None,
    candidate_names: list[str] | None = None,
    software_list: list[str] | None = None,
    auto_create_purchase_request: bool = False,
    notes: str = "",
) -> dict[str, Any]:
    """Cross-department onboarding workflow: checks real laptop & monitor inventory,
    creates onboarding records + 8-step checklists + tracked software access requests,
    and identifies shortages (optionally creating a purchase request when confirmed)."""
    if user.role not in ("hr", "admin"):
        return {"ok": False, "error": "Only HR or Admin users can initiate employee onboarding."}

    count = max(1, min(count, 25))
    join_date = joining_date or _next_monday_iso()
    depts = db_service.list_rows("departments")
    dept = next((d for d in depts if department_name.lower() in d["name"].lower()), depts[0] if depts else None)

    available_laptops = db_service.list_rows("assets", {"category": "laptop", "status": "available"})
    available_monitors = db_service.list_rows("assets", {"category": "monitor", "status": "available"})
    laptops_available = len(available_laptops)
    laptop_shortage = max(0, count - laptops_available)
    monitors_available = len(available_monitors)

    created_records = []
    software_items = software_list or ["GitHub", "Jira", "Slack", "Office VPN"]

    for idx in range(count):
        name = (
            candidate_names[idx]
            if candidate_names and idx < len(candidate_names)
            else f"Incoming {role_title} #{idx + 1}"
        )
        code = db_service.next_code("onboarding", "onboarding_code", "ONB-", 1001)
        has_laptop = idx < laptops_available
        status = "in_progress" if has_laptop else "blocked_inventory"

        ob = db_service.insert_row(
            "onboarding",
            {
                "onboarding_code": code,
                "candidate_name": name,
                "candidate_email": f"newhire.{code.lower()}@officeops.internal",
                "department_id": dept["id"] if dept else None,
                "designation": role_title,
                "joining_date": join_date,
                "created_by_employee_id": user.employee_id,
                "status": status,
                "progress_percent": 0,
                "laptop_allocated": False,
                "notes": notes or (
                    f"Equipment reserved from pool ({available_laptops[idx]['asset_tag']})"
                    if has_laptop
                    else "Blocked: awaiting 1 additional laptop procurement"
                ),
            },
        )

        for task_type, title, owner_dept in DEFAULT_ONBOARDING_TASKS:
            t_status = "blocked" if (task_type == "laptop_allocation" and not has_laptop) else "pending"
            t_note = "Shortage detected — purchase request required" if t_status == "blocked" else None
            db_service.insert_row(
                "onboarding_tasks",
                {
                    "onboarding_id": ob["id"],
                    "task_type": task_type,
                    "title": title,
                    "owner_department": owner_dept,
                    "status": t_status,
                    "due_date": join_date,
                    "notes": t_note,
                },
            )

        for sw in software_items:
            db_service.insert_row(
                "software_access_requests",
                {
                    "onboarding_id": ob["id"],
                    "software_name": sw,
                    "access_level": "developer" if "dev" in role_title.lower() else "standard",
                    "justification": f"Onboarding provisioning for {name} ({role_title})",
                    "status": "pending",
                },
            )
        created_records.append(ob)

    purchase_req = None
    if laptop_shortage > 0 and auto_create_purchase_request:
        pr_res = create_purchase_request(
            user=user,
            item_name="Developer Laptops (16GB/512GB)",
            category="laptop",
            quantity=laptop_shortage,
            reason=f"Onboarding shortage for {count} {role_title}(s) joining {join_date}. {laptops_available} available in stock.",
        )
        if pr_res.get("ok"):
            purchase_req = pr_res["purchase_request"]

    db_service.log_activity(
        actor_employee_id=user.employee_id,
        actor_name=user.full_name,
        action_type="employee_onboarded",
        entity_type="onboarding",
        entity_id=created_records[0]["onboarding_code"],
        description=f"Prepared {count} onboarding checklist(s) for {role_title}(s) joining {join_date}. Available laptops: {laptops_available}, shortage: {laptop_shortage}.",
    )
    db_service.create_notification(
        title=f"Onboarding batch prepared ({count} {role_title}s)",
        message=(
            f"{laptops_available} laptops available, {laptop_shortage} additional needed."
            if laptop_shortage > 0
            else f"All {count} laptops available for {join_date}."
        ),
        severity="warning" if laptop_shortage > 0 else "success",
        category="onboarding",
        target_role="admin",
        link_path="/onboarding",
    )

    return {
        "ok": True,
        "count_created": len(created_records),
        "joining_date": join_date,
        "department": dept["name"] if dept else department_name,
        "laptops_available": laptops_available,
        "monitors_available": monitors_available,
        "laptop_shortage": laptop_shortage,
        "purchase_request_created": purchase_req,
        "records": created_records,
    }


def update_onboarding_task(user: AuthUser, task_id: str, status: str, notes: str | None = None) -> dict[str, Any]:
    if user.role not in ("hr", "admin"):
        return {"ok": False, "error": "Only HR or Admin users can update onboarding tasks."}
    task = db_service.get_by_id("onboarding_tasks", task_id)
    if not task:
        return {"ok": False, "error": "Onboarding task not found."}
    payload: dict[str, Any] = {"status": status}
    if notes is not None:
        payload["notes"] = notes
    updated = db_service.update_row("onboarding_tasks", task_id, payload)

    # Recalculate parent onboarding progress
    all_tasks = db_service.list_rows("onboarding_tasks", {"onboarding_id": task["onboarding_id"]})
    completed = sum(1 for t in all_tasks if t["status"] == "completed")
    pct = int(round((completed / len(all_tasks)) * 100)) if all_tasks else 0
    parent_status = "completed" if pct == 100 else ("blocked_inventory" if any(t["status"] == "blocked" for t in all_tasks) else "in_progress")
    db_service.update_row("onboarding", task["onboarding_id"], {"progress_percent": pct, "status": parent_status})
    return {"ok": True, "task": updated, "progress_percent": pct}


def create_software_access_request(
    user: AuthUser,
    software_name: str,
    access_level: str = "standard",
    justification: str = "",
    onboarding_id: str | None = None,
) -> dict[str, Any]:
    req = db_service.insert_row(
        "software_access_requests",
        {
            "employee_id": user.employee_id if not onboarding_id else None,
            "onboarding_id": onboarding_id,
            "software_name": software_name,
            "access_level": access_level,
            "justification": justification or f"Requested by {user.full_name} via OfficeOps AI",
            "status": "pending",
        },
    )
    db_service.log_activity(
        actor_employee_id=user.employee_id,
        actor_name=user.full_name,
        action_type="software_access_requested",
        entity_type="software_access",
        entity_id=req["id"],
        description=f"Requested {access_level} access to {software_name} (tracked provisioning request).",
    )
    return {"ok": True, "request": req}
