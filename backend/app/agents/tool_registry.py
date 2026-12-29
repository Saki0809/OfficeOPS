"""Controlled Backend Tool Registry for the OfficeOps Supervisor Agent."""

from __future__ import annotations

from typing import Any, Callable
from app.schemas.models import AuthUser
from app.tools import asset_tools, hr_tools, inventory_tools, it_tools, knowledge_tools


def _find_past_solutions_tool(query: str) -> dict[str, Any]:
    from app.api.handover import _match_past_resolutions

    matched_tickets, matched_kb = _match_past_resolutions(query)
    return {"ok": True, "query": query, "past_tickets": matched_tickets, "runbooks": matched_kb}


def get_openai_tool_schemas() -> list[dict[str, Any]]:
    """Return OpenAI-compatible tool schemas verified for Sarvam Chat Completions."""
    return [
        {
            "type": "function",
            "function": {
                "name": "get_device_health",
                "description": "Get live CPU, RAM, disk, network, and heartbeat freshness for the user's assigned computer or a specified device.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "device_id": {"type": "string", "description": "Optional device identifier or hostname (staff only for other users)."}
                    },
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_device_status",
                "description": "List online, offline, warning, and critical devices scoped by user permissions.",
                "parameters": {"type": "object", "properties": {}},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "create_ticket",
                "description": "Create an IT support ticket for the authenticated employee and auto-assign the best available technician.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "title": {"type": "string"},
                        "description": {"type": "string"},
                        "category": {
                            "type": "string",
                            "enum": ["laptop_boot", "slow_performance", "network", "peripherals", "monitor", "software_install", "app_crash", "hardware_replacement", "other"],
                        },
                        "priority": {"type": "string", "enum": ["low", "medium", "high", "critical"]},
                    },
                    "required": ["title", "description", "category"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_ticket_status",
                "description": "Check the status of the employee's previous/latest ticket or a specific ticket number like TKT-1001.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "ticket_number": {"type": "string", "description": "Optional ticket number, e.g. TKT-1001."}
                    },
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "check_asset_availability",
                "description": "Check how many assets of a given category (laptop, monitor, headset, keyboard, mouse, charger) are currently available.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "category": {"type": "string", "description": "Category such as laptop, monitor, keyboard, mouse, headset, charger."}
                    },
                    "required": ["category"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "allocate_asset",
                "description": "Allocate an available asset to the authenticated employee (requires user confirmation first).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "category": {"type": "string"},
                        "notes": {"type": "string"},
                    },
                    "required": ["category"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "check_inventory",
                "description": "Check live inventory stock levels across all items or filtered by category/keyword.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "category_or_query": {"type": "string"}
                    },
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_low_stock_items",
                "description": "Return inventory items currently at or below their minimum stock threshold.",
                "parameters": {"type": "object", "properties": {}},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "create_purchase_request",
                "description": "Create a purchase request pending Admin approval (HR/Admin/Technician only, requires confirmation).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "item_name": {"type": "string"},
                        "category": {"type": "string"},
                        "quantity": {"type": "integer"},
                        "reason": {"type": "string"},
                    },
                    "required": ["item_name", "quantity", "reason"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "create_onboarding",
                "description": "Prepare onboarding checklists, software access requests, and inventory shortage checks for new employees (HR/Admin only).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "count": {"type": "integer"},
                        "role_title": {"type": "string"},
                        "department_name": {"type": "string"},
                        "joining_date": {"type": "string"},
                        "auto_create_purchase_request": {"type": "boolean"},
                    },
                    "required": ["count"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_onboarding_status",
                "description": "Retrieve current onboarding records and task progress.",
                "parameters": {"type": "object", "properties": {}},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "create_software_access_request",
                "description": "Create a tracked software access request (GitHub, Jira, Slack, Figma, AWS, VPN).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "software_name": {"type": "string"},
                        "access_level": {"type": "string"},
                        "justification": {"type": "string"},
                    },
                    "required": ["software_name"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "search_company_knowledge",
                "description": "Search company policies, SLAs, troubleshooting procedures, and FAQs.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                        "category": {"type": "string"},
                    },
                    "required": ["query"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "find_past_solutions",
                "description": "Search past resolved IT/project tickets, teammate troubleshooting notes, and runbooks to ask clarifying diagnostic questions and guide a new employee using proven past fixes.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "Short keywords describing the issue (e.g. 'docker slow laptop', 'vpn disconnects')."},
                    },
                    "required": ["query"],
                },
            },
        },
    ]


def execute_tool(name: str, args: dict[str, Any], user: AuthUser) -> dict[str, Any]:
    """Execute a registered backend tool with the trusted authenticated AuthUser."""
    handlers: dict[str, Callable[[], dict[str, Any]]] = {
        "get_device_health": lambda: it_tools.get_device_health(user, args.get("device_id")),
        "get_device_status": lambda: it_tools.get_device_status(user),
        "create_ticket": lambda: it_tools.create_ticket(
            user=user,
            title=str(args.get("title") or "IT Support Request"),
            description=str(args.get("description") or args.get("title") or "Reported via Voice Assistant"),
            category=str(args.get("category") or "other"),
            priority=str(args.get("priority") or "medium"),
            source="voice_agent",
        ),
        "get_ticket_status": lambda: it_tools.get_ticket_status(user, args.get("ticket_number")),
        "get_employee_tickets": lambda: it_tools.get_employee_tickets(user),
        "check_asset_availability": lambda: asset_tools.check_asset_availability(str(args.get("category") or "monitor")),
        "allocate_asset": lambda: asset_tools.allocate_asset(
            user=user,
            category=args.get("category"),
            asset_id=args.get("asset_id"),
            notes=str(args.get("notes") or "Allocated via OfficeOps Voice Agent"),
        ),
        "get_employee_assets": lambda: asset_tools.get_employee_assets(user),
        "check_inventory": lambda: inventory_tools.check_inventory(args.get("category_or_query")),
        "get_low_stock_items": lambda: inventory_tools.get_low_stock_items(),
        "create_purchase_request": lambda: inventory_tools.create_purchase_request(
            user=user,
            item_name=str(args.get("item_name") or "Equipment"),
            category=str(args.get("category") or "laptop"),
            quantity=int(args.get("quantity") or 1),
            reason=str(args.get("reason") or "Requested via OfficeOps AI"),
        ),
        "create_onboarding": lambda: hr_tools.create_onboarding(
            user=user,
            count=int(args.get("count") or 1),
            role_title=str(args.get("role_title") or "Software Developer"),
            department_name=str(args.get("department_name") or "Engineering"),
            joining_date=args.get("joining_date"),
            auto_create_purchase_request=bool(args.get("auto_create_purchase_request", False)),
        ),
        "get_onboarding_status": lambda: hr_tools.get_onboarding_status(user),
        "create_software_access_request": lambda: hr_tools.create_software_access_request(
            user=user,
            software_name=str(args.get("software_name") or "GitHub"),
            access_level=str(args.get("access_level") or "standard"),
            justification=str(args.get("justification") or ""),
        ),
        "search_company_knowledge": lambda: knowledge_tools.search_company_knowledge(
            query=str(args.get("query") or ""),
            category=args.get("category"),
        ),
        "find_past_solutions": lambda: _find_past_solutions_tool(str(args.get("query") or "")),
        "get_department_information": lambda: knowledge_tools.get_department_information(args.get("name")),
        "get_employee_profile": lambda: knowledge_tools.get_employee_profile(user),
        "get_recent_activities": lambda: knowledge_tools.get_recent_activities(user),
    }

    if name not in handlers:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    try:
        return handlers[name]()
    except Exception as exc:
        return {"ok": False, "error": f"Tool {name} failed: {exc}"}
