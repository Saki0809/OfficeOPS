"""IT Support & Device Monitoring Agent Tools."""

from __future__ import annotations

from typing import Any
from app.schemas.models import AuthUser
from app.services.db_service import db_service
from app.utils.helpers import utcnow_iso


def match_best_technician(category: str) -> dict[str, Any] | None:
    """Rule-based technician assignment considering skills, availability, and current workload."""
    technicians = db_service.list_rows("technicians")
    employees = {e["id"]: e for e in db_service.list_rows("employees")}
    tickets = db_service.list_rows("tickets")

    candidates = []
    for tech in technicians:
        if not tech.get("is_available"):
            continue
        active_count = sum(
            1 for t in tickets
            if t.get("assigned_technician_id") == tech["id"]
            and t.get("status") in ("open", "assigned", "in_progress", "waiting_for_employee")
        )
        max_tickets = int(tech.get("max_active_tickets") or 6)
        if active_count >= max_tickets:
            continue
        skills = tech.get("skills") or []
        skill_match = 1 if category in skills else 0
        candidates.append((skill_match, -active_count, tech, active_count))

    if not candidates:
        return None
    candidates.sort(key=lambda c: (c[0], c[1]), reverse=True)
    _, _, best, workload = candidates[0]
    emp = employees.get(best["employee_id"])
    return {
        **best,
        "full_name": emp["full_name"] if emp else "Technician",
        "email": emp["email"] if emp else None,
        "active_workload": workload,
    }


def get_device_health(user: AuthUser, device_id: str | None = None) -> dict[str, Any]:
    """Retrieve real device telemetry for the authenticated user's device (or specified device for staff)."""
    devices = db_service.get_enriched_devices()
    if device_id:
        matches = [d for d in devices if d["id"] == device_id or d["device_identifier"] == device_id or d["hostname"] == device_id]
        if not matches:
            return {"ok": False, "error": "Device not found."}
        dev = matches[0]
        if user.role == "employee" and dev.get("assigned_employee_id") != user.employee_id:
            return {"ok": False, "error": "You are only authorized to inspect your own assigned device."}
        return {"ok": True, "device": dev}

    user_devices = [d for d in devices if d.get("assigned_employee_id") == user.employee_id]
    if not user_devices:
        return {
            "ok": True,
            "device": None,
            "message": "No monitored device is currently linked to your employee profile.",
        }
    return {"ok": True, "device": user_devices[0], "all_user_devices": user_devices}


def get_device_status(user: AuthUser) -> dict[str, Any]:
    """List device statuses scoped to the user's authorization."""
    devices = db_service.get_enriched_devices()
    if user.role == "employee":
        devices = [d for d in devices if d.get("assigned_employee_id") == user.employee_id]
    offline = [d for d in devices if d["health_status"] == "offline"]
    critical = [d for d in devices if d["health_status"] == "critical"]
    warning = [d for d in devices if d["health_status"] == "warning"]
    return {
        "ok": True,
        "total": len(devices),
        "online": len(devices) - len(offline),
        "offline": len(offline),
        "critical": len(critical),
        "warning": len(warning),
        "devices": devices,
    }


def get_employee_tickets(user: AuthUser, include_resolved: bool = True) -> dict[str, Any]:
    tickets = db_service.get_enriched_tickets(employee_id=user.employee_id)
    if not include_resolved:
        tickets = [t for t in tickets if t["status"] not in ("resolved", "closed")]
    return {"ok": True, "count": len(tickets), "tickets": tickets}


def get_ticket_status(user: AuthUser, ticket_number: str | None = None) -> dict[str, Any]:
    tickets = db_service.get_enriched_tickets()
    if user.role == "employee":
        tickets = [t for t in tickets if t["employee_id"] == user.employee_id]
    if ticket_number:
        tn = ticket_number.upper().strip()
        matched = [t for t in tickets if t["ticket_number"].upper() == tn or t["id"] == ticket_number]
        if not matched:
            return {"ok": False, "error": f"Ticket {ticket_number} not found or access denied."}
        return {"ok": True, "ticket": matched[0]}
    if not tickets:
        return {"ok": True, "ticket": None, "message": "No tickets found."}
    return {"ok": True, "ticket": tickets[0], "recent_tickets": tickets[:5]}


def create_ticket(
    user: AuthUser,
    title: str,
    description: str,
    category: str = "other",
    priority: str = "medium",
    device_id: str | None = None,
    source: str = "voice_agent",
    idempotency_key: str | None = None,
) -> dict[str, Any]:
    if idempotency_key:
        existing = db_service.get_one("tickets", {"idempotency_key": idempotency_key})
        if existing:
            return {"ok": True, "duplicate_prevented": True, "ticket": existing}

    # Resolve device automatically if employee has one
    if not device_id:
        user_devices = db_service.list_rows("devices", {"assigned_employee_id": user.employee_id})
        if user_devices:
            device_id = user_devices[0]["id"]

    # Upgrade priority if recurring performance issue & critical RAM
    prior_same = [
        t for t in db_service.list_rows("tickets", {"employee_id": user.employee_id})
        if t.get("category") == category
    ]
    if category == "slow_performance" and len(prior_same) >= 1 and priority == "medium":
        priority = "high"

    tech = match_best_technician(category)
    ticket_number = db_service.next_code("tickets", "ticket_number", "TKT-", 1001)
    status = "assigned" if tech else "open"

    ticket = db_service.insert_row(
        "tickets",
        {
            "ticket_number": ticket_number,
            "employee_id": user.employee_id,
            "department_id": user.department_id,
            "title": title.strip(),
            "description": description.strip(),
            "category": category,
            "priority": priority,
            "assigned_technician_id": tech["id"] if tech else None,
            "device_id": device_id,
            "status": status,
            "source": source,
            "idempotency_key": idempotency_key,
        },
    )

    if tech:
        db_service.update_row("technicians", tech["id"], {"current_workload": tech["active_workload"] + 1})
        db_service.create_notification(
            title=f"New ticket assigned: {ticket_number}",
            message=f"{user.full_name}: {title} ({priority})",
            severity="warning" if priority in ("high", "critical") else "info",
            category="ticket",
            employee_id=tech["employee_id"],
            link_path=f"/tickets/{ticket['id']}",
        )
    else:
        db_service.create_notification(
            title=f"Unassigned ticket: {ticket_number}",
            message=f"No available technician matched for {category}. Admin action needed.",
            severity="warning",
            category="ticket",
            target_role="admin",
            link_path=f"/tickets/{ticket['id']}",
        )

    db_service.create_notification(
        title=f"Ticket created: {ticket_number}",
        message=f"Status: {status}." + (f" Assigned to {tech['full_name']}." if tech else " Awaiting technician assignment."),
        severity="success",
        category="ticket",
        employee_id=user.employee_id,
        link_path=f"/tickets/{ticket['id']}",
    )

    db_service.log_activity(
        actor_employee_id=user.employee_id,
        actor_name=user.full_name,
        action_type="ticket_created",
        entity_type="ticket",
        entity_id=ticket_number,
        description=f"Created {priority}-priority ticket {ticket_number} ({title})" + (f", assigned to {tech['full_name']}." if tech else "."),
    )

    return {
        "ok": True,
        "ticket": {
            **ticket,
            "technician_name": tech["full_name"] if tech else None,
            "recurring_count": len(prior_same),
        },
    }


def assign_technician(user: AuthUser, ticket_id: str, technician_id: str | None = None) -> dict[str, Any]:
    if user.role not in ("admin", "technician"):
        return {"ok": False, "error": "Only IT technicians or admins can reassign tickets."}
    ticket = db_service.get_by_id("tickets", ticket_id)
    if not ticket:
        return {"ok": False, "error": "Ticket not found."}

    if technician_id:
        tech = db_service.get_by_id("technicians", technician_id)
        if not tech:
            return {"ok": False, "error": "Technician not found."}
        emp = db_service.get_by_id("employees", tech["employee_id"])
        tech_name = emp["full_name"] if emp else "Technician"
    else:
        matched = match_best_technician(ticket["category"])
        if not matched:
            return {"ok": False, "error": "No available technician found."}
        tech = matched
        tech_name = matched["full_name"]

    updated = db_service.update_row(
        "tickets",
        ticket_id,
        {"assigned_technician_id": tech["id"], "status": "assigned" if ticket["status"] == "open" else ticket["status"]},
    )
    db_service.log_activity(
        actor_employee_id=user.employee_id,
        actor_name=user.full_name,
        action_type="technician_assigned",
        entity_type="ticket",
        entity_id=ticket["ticket_number"],
        description=f"Assigned {tech_name} to {ticket['ticket_number']}.",
    )
    return {"ok": True, "ticket": updated, "technician_name": tech_name}


def update_ticket_status(
    user: AuthUser,
    ticket_id: str,
    status: str,
    resolution_notes: str | None = None,
) -> dict[str, Any]:
    if user.role not in ("admin", "technician"):
        return {"ok": False, "error": "Only IT technicians or admins can update ticket status."}
    ticket = db_service.get_by_id("tickets", ticket_id)
    if not ticket:
        return {"ok": False, "error": "Ticket not found."}
    payload: dict[str, Any] = {"status": status}
    if resolution_notes:
        payload["resolution_notes"] = resolution_notes
    if status in ("resolved", "closed"):
        payload["resolved_at"] = utcnow_iso()
    updated = db_service.update_row("tickets", ticket_id, payload)
    db_service.log_activity(
        actor_employee_id=user.employee_id,
        actor_name=user.full_name,
        action_type="ticket_resolved" if status in ("resolved", "closed") else "ticket_updated",
        entity_type="ticket",
        entity_id=ticket["ticket_number"],
        description=f"Updated {ticket['ticket_number']} status to {status}.",
    )
    db_service.create_notification(
        title=f"Ticket {ticket['ticket_number']} is now {status.replace('_', ' ')}",
        message=resolution_notes or f"Updated by {user.full_name}.",
        severity="success" if status in ("resolved", "closed") else "info",
        category="ticket",
        employee_id=ticket["employee_id"],
        link_path=f"/tickets/{ticket_id}",
    )
    return {"ok": True, "ticket": updated}
