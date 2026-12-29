from fastapi import APIRouter, Depends, HTTPException, Query

from app.middleware.auth import get_current_user
from app.schemas.models import AuthUser, TicketCreateRequest, TicketUpdateRequest
from app.services.db_service import db_service
from app.tools import it_tools

router = APIRouter(prefix="/api/tickets", tags=["IT Tickets"])


@router.get("")
def list_tickets(
    status: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    search: str | None = Query(default=None),
    user: AuthUser = Depends(get_current_user),
):
    emp_filter = user.employee_id if user.role == "employee" else None
    tickets = db_service.get_enriched_tickets(employee_id=emp_filter, status=status, priority=priority)
    if search:
        q = search.lower().strip()
        tickets = [
            t for t in tickets
            if q in t["ticket_number"].lower()
            or q in t["title"].lower()
            or q in t["description"].lower()
            or q in (t.get("employee_name") or "").lower()
        ]
    technicians = db_service.list_rows("technicians")
    employees = {e["id"]: e for e in db_service.list_rows("employees")}
    tech_list = [
        {**tc, "full_name": employees[tc["employee_id"]]["full_name"] if tc["employee_id"] in employees else "Tech"}
        for tc in technicians
    ]
    return {"tickets": tickets, "technicians": tech_list}


@router.post("", status_code=201)
def create_ticket(payload: TicketCreateRequest, user: AuthUser = Depends(get_current_user)):
    res = it_tools.create_ticket(
        user=user,
        title=payload.title,
        description=payload.description,
        category=payload.category,
        priority=payload.priority,
        device_id=payload.device_id,
        source=payload.source,
        idempotency_key=payload.idempotency_key,
    )
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error", "Failed to create ticket"))
    return res


@router.get("/{ticket_id}")
def get_ticket(ticket_id: str, user: AuthUser = Depends(get_current_user)):
    tickets = db_service.get_enriched_tickets()
    ticket = next((t for t in tickets if t["id"] == ticket_id or t["ticket_number"] == ticket_id), None)
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    if user.role == "employee" and ticket["employee_id"] != user.employee_id:
        raise HTTPException(status_code=403, detail="Access denied")
    comments = db_service.list_rows("ticket_comments", {"ticket_id": ticket["id"]}, order_by="created_at")
    if user.role == "employee":
        comments = [c for c in comments if not c.get("is_internal")]
    device = db_service.get_by_id("devices", ticket["device_id"]) if ticket.get("device_id") else None
    return {"ticket": ticket, "comments": comments, "device": device}


@router.patch("/{ticket_id}")
def update_ticket(ticket_id: str, payload: TicketUpdateRequest, user: AuthUser = Depends(get_current_user)):
    ticket = db_service.get_by_id("tickets", ticket_id)
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")

    if payload.comment and payload.comment.strip():
        if user.role == "employee" and ticket["employee_id"] != user.employee_id:
            raise HTTPException(status_code=403, detail="Access denied")
        db_service.insert_row(
            "ticket_comments",
            {
                "ticket_id": ticket_id,
                "author_employee_id": user.employee_id,
                "author_name": user.full_name,
                "body": payload.comment.strip(),
                "is_internal": payload.is_internal if user.role != "employee" else False,
            },
        )

    if payload.status:
        res = it_tools.update_ticket_status(user, ticket_id, payload.status, payload.resolution_notes)
        if not res.get("ok"):
            raise HTTPException(status_code=403, detail=res.get("error"))
    elif payload.priority and user.role in ("admin", "technician"):
        db_service.update_row("tickets", ticket_id, {"priority": payload.priority})

    return get_ticket(ticket_id, user)


@router.post("/{ticket_id}/assign")
def assign_ticket(ticket_id: str, technician_id: str | None = None, user: AuthUser = Depends(get_current_user)):
    res = it_tools.assign_technician(user, ticket_id, technician_id)
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error"))
    return res
