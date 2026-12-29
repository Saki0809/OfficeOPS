"""
Institutional Memory, Skill-Gap Analysis & Guided Troubleshooting Router.

Solves the real-world enterprise handover problem:
When experienced employees leave or switch roles, new hires hit the exact same
issues. Every resolved ticket + troubleshooting note + knowledge base article
becomes live institutional memory that guides the new hire with clarifying
questions step-by-step until the issue is resolved.

Designed to be cleanly consumed by both the React UI and the Voice Agent.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.middleware.auth import get_current_user, require_roles
from app.schemas.models import AuthUser
from app.services.db_service import db_service
from app.services.gemini_service import GeminiServiceError, gemini_service

logger = logging.getLogger("officeops.handover")

router = APIRouter(prefix="/api/handover", tags=["Institutional Memory & Handover"])


class GuideMessage(BaseModel):
    role: str = Field(..., pattern="^(user|assistant)$")
    content: str = Field(..., min_length=1, max_length=2000)


class GuideRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    history: list[GuideMessage] = Field(default_factory=list)
    language: str = "en-IN"


class SaveKnowledgeRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    content: str = Field(..., min_length=10, max_length=4000)
    category: str = "troubleshooting"
    tags: list[str] = Field(default_factory=list)


def _match_past_resolutions(query: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Find real resolved tickets, comments, and KB runbooks matching the user's issue."""
    terms = [
        t.lower().strip(".,?!;:'\"")
        for t in (query or "").split()
        if len(t.strip(".,?!;:'\"")) > 2
    ]
    stop = {"the", "and", "for", "with", "that", "this", "have", "from", "was", "are", "not", "but", "you", "your", "can", "how", "why", "what", "when", "does", "getting", "having", "issue", "problem", "help", "again", "very", "too"}
    keywords = [t for t in terms if t not in stop]

    all_tickets = db_service.get_enriched_tickets()
    resolved_tickets = [
        t for t in all_tickets
        if t.get("status") in ("resolved", "closed") or t.get("resolution_notes")
    ]
    all_comments = db_service.list_rows("ticket_comments")
    comments_by_ticket: dict[str, list[dict[str, Any]]] = {}
    for c in all_comments:
        comments_by_ticket.setdefault(c["ticket_id"], []).append(c)

    scored_tickets: list[tuple[int, dict[str, Any]]] = []
    for tk in resolved_tickets:
        t_comments = [c["body"] for c in comments_by_ticket.get(tk["id"], [])]
        hay = " ".join([
            tk.get("title", ""),
            tk.get("description", ""),
            tk.get("category", "").replace("_", " "),
            tk.get("resolution_notes") or "",
            " ".join(t_comments),
        ]).lower()
        score = sum(
            3 if kw in (tk.get("title", "").lower() + " " + tk.get("category", "").lower())
            else (1 if kw in hay else 0)
            for kw in keywords
        )
        # Boost slightly if keywords mention slow/laptop/docker/ram/vpn/figma
        if score > 0 or not keywords:
            scored_tickets.append((
                score,
                {
                    "id": tk["id"],
                    "ticket_number": tk["ticket_number"],
                    "title": tk["title"],
                    "category": tk["category"],
                    "priority": tk["priority"],
                    "resolved_by": tk.get("technician_name") or "IT Team",
                    "employee_name": tk.get("employee_name"),
                    "resolution_notes": tk.get("resolution_notes") or "Marked resolved without detailed notes.",
                    "comments": t_comments[-3:],
                    "resolved_at": tk.get("resolved_at"),
                },
            ))

    scored_tickets.sort(key=lambda x: x[0], reverse=True)
    matched_tickets = [item for sc, item in scored_tickets[:4] if sc > 0 or len(scored_tickets) <= 2]

    kb_entries = db_service.search_knowledge(query)
    if not kb_entries and keywords:
        kb_entries = db_service.search_knowledge(" ".join(keywords[:3]))
    matched_kb = [
        {
            "id": e["id"],
            "title": e["title"],
            "category": e["category"],
            "content": e["content"],
            "updated_by_name": e.get("updated_by_name") or "Team",
        }
        for e in kb_entries[:3]
    ]

    return matched_tickets, matched_kb


def _compute_skill_coverage() -> dict[str, Any]:
    technicians = db_service.list_rows("technicians")
    employees = {e["id"]: e for e in db_service.list_rows("employees")}
    tickets = db_service.list_rows("tickets")

    skill_map: dict[str, list[dict[str, str]]] = {}
    for tc in technicians:
        emp = employees.get(tc["employee_id"], {})
        entry = {
            "employee_id": tc["employee_id"],
            "name": emp.get("full_name", "Technician"),
            "specialization": tc.get("specialization", "IT"),
        }
        for skill in tc.get("skills") or []:
            skill_map.setdefault(skill, []).append(entry)

    skills_summary = []
    single_points_of_failure = []
    for skill, owners in sorted(skill_map.items()):
        risk = "critical" if len(owners) == 1 else ("medium" if len(owners) == 2 else "healthy")
        row = {
            "skill": skill,
            "label": skill.replace("_", " ").title(),
            "owner_count": len(owners),
            "owners": owners,
            "risk_level": risk,
        }
        skills_summary.append(row)
        if len(owners) == 1:
            single_points_of_failure.append(row)

    resolved_count = sum(1 for t in tickets if t.get("status") in ("resolved", "closed"))
    documented_count = sum(1 for t in tickets if t.get("resolution_notes"))
    knowledge_count = len(db_service.list_rows("company_knowledge"))

    return {
        "skills": skills_summary,
        "single_points_of_failure": single_points_of_failure,
        "memory_stats": {
            "resolved_tickets": resolved_count,
            "documented_fixes": documented_count,
            "knowledge_articles": knowledge_count,
            "capture_rate_percent": int(round((documented_count / resolved_count) * 100)) if resolved_count else 100,
        },
    }


@router.get("/insights")
def get_handover_insights(user: AuthUser = Depends(require_roles("admin", "hr"))):
    """Return skill coverage matrix, bus-factor=1 alerts, and institutional memory stats."""
    coverage = _compute_skill_coverage()
    employees = db_service.get_enriched_employees()
    return {
        **coverage,
        "employees": [
            {
                "id": e["id"],
                "full_name": e["full_name"],
                "employee_code": e["employee_code"],
                "department_name": e["department_name"],
                "designation": e["designation"],
                "role": e["role"],
                "status": e["status"],
            }
            for e in employees
        ],
    }


@router.get("/employee/{employee_id}")
def get_employee_handover_impact(
    employee_id: str,
    user: AuthUser = Depends(require_roles("admin", "hr")),
):
    """Analyze the exact risk & handover checklist if an employee leaves or switches roles."""
    emp = db_service.get_by_id("employees", employee_id)
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found.")

    dept = db_service.get_by_id("departments", emp["department_id"]) if emp.get("department_id") else None
    all_tickets = db_service.get_enriched_tickets()
    tech = db_service.get_one("technicians", {"employee_id": employee_id})

    # Tickets raised by employee or assigned to them as technician
    active_tickets = [
        t for t in all_tickets
        if (t["employee_id"] == employee_id or (tech and t.get("assigned_technician_id") == tech["id"]))
        and t["status"] in ("open", "assigned", "in_progress", "waiting_for_employee")
    ]
    resolved_by_or_for = [
        t for t in all_tickets
        if (t["employee_id"] == employee_id or (tech and t.get("assigned_technician_id") == tech["id"]))
        and t["status"] in ("resolved", "closed")
    ]
    assigned_assets = db_service.list_rows("assets", {"assigned_employee_id": employee_id})

    coverage = _compute_skill_coverage()
    unique_skills_at_risk = [
        s for s in coverage["single_points_of_failure"]
        if any(o["employee_id"] == employee_id for o in s["owners"])
    ]
    all_skills = [
        s for s in coverage["skills"]
        if any(o["employee_id"] == employee_id for o in s["owners"])
    ]

    risk_level = (
        "critical" if len(unique_skills_at_risk) >= 2
        else "high" if len(unique_skills_at_risk) == 1 or len(active_tickets) >= 2
        else "medium" if assigned_assets or active_tickets
        else "low"
    )

    handover_steps = []
    if unique_skills_at_risk:
        names = ", ".join(s["label"] for s in unique_skills_at_risk)
        handover_steps.append(f"Document & shadow critical bus-factor-1 skills: {names}.")
    if active_tickets:
        handover_steps.append(f"Reassign {len(active_tickets)} active ticket(s) with current debugging notes.")
    if resolved_by_or_for:
        handover_steps.append(f"Link {len(resolved_by_or_for)} resolved ticket(s) to the Guided Troubleshooter for the replacement.")
    if assigned_assets:
        handover_steps.append(f"Schedule return & reassignment of {len(assigned_assets)} assigned asset(s).")
    handover_steps.append("Run a 30-minute Q&A capture session and publish missing steps to the Knowledge Base.")

    return {
        "employee": {
            "id": emp["id"],
            "full_name": emp["full_name"],
            "employee_code": emp["employee_code"],
            "designation": emp["designation"],
            "department_name": dept["name"] if dept else "Unassigned",
            "status": emp["status"],
        },
        "risk_level": risk_level,
        "skills": all_skills,
        "unique_skills_at_risk": unique_skills_at_risk,
        "active_tickets": active_tickets,
        "resolved_tickets": resolved_by_or_for[:6],
        "assigned_assets": assigned_assets,
        "handover_checklist": handover_steps,
    }


@router.post("/guide")
async def guided_troubleshooting(
    payload: GuideRequest,
    user: AuthUser = Depends(get_current_user),
):
    """Guide an employee / new hire step-by-step using real past fixes from previous employees."""
    # Combine recent user turns so follow-up answers keep matching the right historical tickets
    combined_query = " ".join(
        [m.content for m in payload.history if m.role == "user"][-3:] + [payload.message]
    )
    matched_tickets, matched_kb = _match_past_resolutions(combined_query)

    # Fallback: include all documented resolved tickets if query is very short
    if not matched_tickets:
        all_t = db_service.get_enriched_tickets()
        matched_tickets = [
            {
                "id": t["id"],
                "ticket_number": t["ticket_number"],
                "title": t["title"],
                "category": t["category"],
                "priority": t["priority"],
                "resolved_by": t.get("technician_name") or "IT Team",
                "employee_name": t.get("employee_name"),
                "resolution_notes": t.get("resolution_notes") or "Marked resolved.",
                "comments": [],
                "resolved_at": t.get("resolved_at"),
            }
            for t in all_t
            if t.get("status") in ("resolved", "closed")
        ][:3]

    lower_msg = payload.message.lower()
    user_confirmed_fixed = any(
        phrase in lower_msg
        for phrase in ("that fixed it", "fixed", "works now", "working now", "clarified", "solved", "thank you it works", "got it", "understood")
    )

    system_prompt = f"""You are **OfficeOps Institutional Memory Mentor** — a calm, sharp colleague helping a new employee ({user.full_name}, {user.department_name or 'Team'}) solve a problem by passing on **EXACTLY what previous employees faced and did to solve it**.

REAL PAST RESOLVED TICKETS FROM THIS COMPANY (USE ONLY THESE — DO NOT INVENT TICKETS OR FIXES):
{json.dumps(matched_tickets, default=str, indent=2)}

REAL COMPANY RUNBOOKS & KNOWLEDGE BASE:
{json.dumps(matched_kb, default=str, indent=2)}

INSTRUCTIONS:
1. Respond in **strict JSON** with these exact keys:
   {{
     "reply": "string (concise, warm, voice-friendly guidance — 2 to 4 sentences max)",
     "resolved": boolean (true ONLY if the user confirms the issue is clarified/fixed),
     "quick_replies": ["2 or 3 short clickable reply options for the user to answer your clarifying question"],
     "suggested_fix_title": "short title if resolved and worth saving to Knowledge Base, else null"
   }}
2. If the user's description is still ambiguous (first turn or unclear root cause), **acknowledge the closest past ticket/runbook by ticket number & who solved it**, then ask **ONE crisp clarifying diagnostic question** to narrow down whether they're hitting the exact same failure!
3. Once clarified, walk them step-by-step through the exact solution the previous employee used, and ask if that clarified or resolved their issue.
4. Keep `reply` free of markdown tables/code blocks so the voice agent can speak it naturally later.
5. Never invent facts outside the provided tickets and runbooks. If no past ticket matches, say so honestly and ask a clarifying question to capture the new issue.
"""

    llm_mode = "gemini_live"
    reply_data: dict[str, Any] | None = None

    if gemini_service.is_live:
        messages = [{"role": "system", "content": system_prompt}]
        for m in payload.history[-8:]:
            messages.append({"role": m.role, "content": m.content})
        messages.append({"role": "user", "content": payload.message})

        try:
            resp = await gemini_service.chat_completion(
                messages=messages,
                temperature=0.25,
                max_tokens=500,
            )
            raw_text = (resp.get("choices") or [{}])[0].get("message", {}).get("content", "")
            cleaned = raw_text.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.strip("`").replace("json\n", "", 1).replace("json\r\n", "", 1).strip()
            parsed = json.loads(cleaned)
            if isinstance(parsed, dict) and parsed.get("reply"):
                reply_data = {
                    "reply": str(parsed["reply"]),
                    "resolved": bool(parsed.get("resolved", user_confirmed_fixed)),
                    "quick_replies": [str(x) for x in (parsed.get("quick_replies") or [])][:3],
                    "suggested_fix_title": parsed.get("suggested_fix_title"),
                }
        except (GeminiServiceError, json.JSONDecodeError, ValueError) as exc:
            logger.warning("Handover mentor Gemini call fell back cleanly: %s", exc)
            llm_mode = "dev_fallback"
    else:
        llm_mode = "dev_fallback"

    if reply_data is None:
        if user_confirmed_fixed:
            reply_data = {
                "reply": "Glad that clarified and resolved your issue! Would you like to save these steps to the Company Knowledge Base so the next teammate gets guided even faster?",
                "resolved": True,
                "quick_replies": ["Save this fix to Knowledge Base", "I have another question"],
                "suggested_fix_title": matched_tickets[0]["title"] if matched_tickets else "New Troubleshooting Fix",
            }
        elif matched_tickets:
            top = matched_tickets[0]
            turn_count = sum(1 for m in payload.history if m.role == "user")
            if turn_count == 0:
                reply_data = {
                    "reply": (
                        f"I found a similar past issue in {top['ticket_number']} ({top['title']}), "
                        f"previously resolved by {top['resolved_by']}. "
                        f"Quick check so I can guide you accurately: are you seeing this under the same condition, or did it start after a recent change?"
                    ),
                    "resolved": False,
                    "quick_replies": [
                        "Yes, exact same condition",
                        "It started after a recent update",
                        "Show me the previous fix steps",
                    ],
                    "suggested_fix_title": None,
                }
            else:
                reply_data = {
                    "reply": (
                        f"Here's exactly how {top['resolved_by']} solved {top['ticket_number']}: "
                        f"{top['resolution_notes']} "
                        f"Does trying that clarify or resolve what you're seeing?"
                    ),
                    "resolved": False,
                    "quick_replies": [
                        "That fixed it, thanks!",
                        "Still stuck — need more help",
                    ],
                    "suggested_fix_title": top["title"],
                }
        else:
            reply_data = {
                "reply": "I don't see an exact past ticket for that yet. Can you tell me which app, system, or step fails and any error message you see? I'll help narrow it down and save the solution for future teammates.",
                "resolved": False,
                "quick_replies": ["Laptop / Docker slowness", "VPN disconnecting", "App crashing on export"],
                "suggested_fix_title": None,
            }

    return {
        "ok": True,
        "provider_mode": llm_mode,
        **reply_data,
        "matched_tickets": matched_tickets,
        "matched_knowledge": matched_kb,
    }


@router.post("/save-knowledge", status_code=201)
def save_captured_fix(
    payload: SaveKnowledgeRequest,
    user: AuthUser = Depends(get_current_user),
):
    """Capture a newly clarified troubleshooting solution into company_knowledge."""
    entry = db_service.insert_row(
        "company_knowledge",
        {
            "title": payload.title.strip(),
            "category": payload.category if payload.category in (
                "it_policy", "troubleshooting", "asset_policy", "software_access",
                "hr_policy", "onboarding", "department", "faq", "approval_rules"
            ) else "troubleshooting",
            "content": payload.content.strip(),
            "tags": payload.tags or ["handover", "captured-fix"],
            "is_published": True,
            "updated_by_name": user.full_name,
        },
    )
    db_service.log_activity(
        actor_employee_id=user.employee_id,
        actor_name=user.full_name,
        action_type="knowledge_captured",
        entity_type="knowledge",
        entity_id=entry["id"],
        description=f"Captured troubleshooting fix into Institutional Memory: {payload.title}.",
    )
    return {"ok": True, "entry": entry}
