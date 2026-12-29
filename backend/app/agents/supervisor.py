"""
OfficeOps Supervisor Agent.

Single centralized supervisor orchestrating:
1. Authenticated identity resolution (never trusts LLM-supplied IDs).
2. Targeted live context retrieval (device health, ticket history, inventory).
3. Sarvam AI LLM tool-calling loop when SARVAM_API_KEY is configured.
4. Clearly labeled deterministic dev_fallback NLU when SARVAM_API_KEY is absent,
   executing the EXACT SAME backend tools and real database operations across
   English, Telugu, and Tenglish!
5. Confirmation gates for sensitive mutating actions (tickets follow-ups, asset
   allocations, purchase requests).
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from app.agents.context_manager import retrieve_user_context
from app.agents.prompts import build_supervisor_system_prompt
from app.agents.tool_registry import execute_tool, get_openai_tool_schemas
from app.config import get_settings
from app.schemas.models import AuthUser
from app.services.db_service import db_service
from app.services.gemini_service import GeminiServiceError, gemini_service
from app.services.sarvam_service import SarvamServiceError, sarvam_service
from app.utils.helpers import detect_language_hint

logger = logging.getLogger("officeops.supervisor")

# Pending confirmations persisted per conversation ID in memory (plus DB message metadata)
_PENDING_ACTIONS: dict[str, dict[str, Any]] = {}

WORD_NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "okati": 1, "rendu": 2, "moodu": 3,
    "naalugu": 4, "aidu": 5, "ఐదు": 5, "ఒక": 1,
}


def _extract_count(text: str, default: int = 1) -> int:
    m = re.search(r"\b(\d+)\b", text)
    if m:
        return max(1, min(int(m.group(1)), 25))
    lower = text.lower()
    for word, val in WORD_NUMBERS.items():
        if re.search(rf"\b{re.escape(word)}\b", lower) or (word in ("ఐదు", "ఒక") and word in text):
            return val
    return default


def _is_affirmative(text: str) -> bool:
    lower = text.lower().strip()
    yes_tokens = (
        "yes", "yeah", "yep", "sure", "ok", "okay", "please do", "go ahead", "confirm",
        "create it", "do it", "proceed", "avunu", "sare", "cheyyi", "cheyandi", "chesayi", "అవును", "సరే", "చేయండి", "చేయి",
    )
    return any(tok == lower or tok in lower for tok in yes_tokens)


class SupervisorAgent:
    def active_llm_mode(self) -> str:
        """Select the supervisor brain according to LLM_PROVIDER and available keys."""
        pref = (get_settings().llm_provider or "auto").lower().strip()
        if pref == "gemini":
            return "gemini_live" if gemini_service.is_live else "dev_fallback"
        if pref == "sarvam":
            return "sarvam_live" if sarvam_service.is_live else "dev_fallback"
        if pref == "fallback":
            return "dev_fallback"
        # auto: prefer Gemini Supervisor for multi-step reasoning, then Sarvam LLM, then dev_fallback
        if gemini_service.is_live:
            return "gemini_live"
        if sarvam_service.is_live:
            return "sarvam_live"
        return "dev_fallback"

    def active_supervisor_model(self) -> str:
        mode = self.active_llm_mode()
        if mode == "gemini_live":
            return gemini_service.model_name
        if mode == "sarvam_live":
            return get_settings().sarvam_llm_model
        return "deterministic-fallback"

    def _ensure_conversation(self, user: AuthUser, conversation_id: str | None, language: str, first_msg: str) -> dict[str, Any]:
        if conversation_id:
            existing = db_service.get_by_id("conversations", conversation_id)
            if existing and (existing.get("employee_id") == user.employee_id or user.role == "admin"):
                return existing
        title = (first_msg or "Voice Session")[:60]
        return db_service.insert_row(
            "conversations",
            {
                "employee_id": user.employee_id,
                "title": title,
                "language": language,
                "status": "active",
            },
        )

    def _get_history(self, conversation_id: str, limit: int = 10) -> list[dict[str, Any]]:
        rows = db_service.list_rows("conversation_messages", {"conversation_id": conversation_id}, order_by="created_at")
        return rows[-limit:]

    async def handle_message(
        self,
        user: AuthUser,
        message: str,
        conversation_id: str | None = None,
        preferred_language: str = "auto",
        confirm_action: bool = False,
        pending_action_id: str | None = None,
        include_tts: bool = True,
    ) -> dict[str, Any]:
        clean_msg = (message or "").strip()
        if not clean_msg:
            return {"ok": False, "error": "Message cannot be empty."}

        detected_lang = detect_language_hint(clean_msg, preferred_language)
        conv = self._ensure_conversation(user, conversation_id, detected_lang, clean_msg)
        conv_id = conv["id"]

        # Persist user message
        db_service.insert_row(
            "conversation_messages",
            {
                "conversation_id": conv_id,
                "role": "user",
                "content": clean_msg,
                "language": detected_lang,
            },
        )

        # Retrieve targeted company context
        context = retrieve_user_context(user, clean_msg)
        tool_events: list[dict[str, Any]] = []
        pending_confirmation: dict[str, Any] | None = None
        intent = "GENERAL_COMPANY_QUERY"
        provider_mode = self.active_llm_mode()
        supervisor_model = self.active_supervisor_model()

        # 1) Check if user is confirming a previously queued sensitive action
        queued = _PENDING_ACTIONS.get(pending_action_id or conv_id)
        if queued and (confirm_action or _is_affirmative(clean_msg)):
            _PENDING_ACTIONS.pop(pending_action_id or conv_id, None)
            _PENDING_ACTIONS.pop(conv_id, None)
            tool_name = queued["tool_name"]
            tool_args = queued["tool_args"]
            intent = queued.get("intent", "CONFIRMED_ACTION")
            result = execute_tool(tool_name, tool_args, user)
            tool_events.append({"tool": tool_name, "args": tool_args, "result": result})
            reply_text = self._format_confirmed_action_reply(tool_name, result, queued.get("language") or detected_lang)
        elif provider_mode in ("gemini_live", "sarvam_live"):
            # 2) Live LLM Orchestration (Gemini Supervisor or Sarvam LLM) with tool calling
            try:
                reply_text, intent, tool_events, pending_confirmation = await self._run_llm_supervisor(
                    provider_mode, user, clean_msg, conv_id, context, detected_lang
                )
            except (GeminiServiceError, SarvamServiceError) as exc:
                logger.warning("%s failed (%s); falling back to dev_fallback supervisor.", provider_mode, exc)
                provider_mode = "dev_fallback"
                supervisor_model = "deterministic-fallback"
                reply_text, intent, tool_events, pending_confirmation = self._run_fallback_supervisor(
                    user, clean_msg, conv_id, context, detected_lang
                )
        else:
            # 3) Clearly labeled local dev fallback executing ALL REAL tools & DB mutations
            reply_text, intent, tool_events, pending_confirmation = self._run_fallback_supervisor(
                user, clean_msg, conv_id, context, detected_lang
            )

        # Persist assistant message
        db_service.insert_row(
            "conversation_messages",
            {
                "conversation_id": conv_id,
                "role": "assistant",
                "content": reply_text,
                "language": detected_lang,
                "intent": intent,
                "tool_calls": tool_events,
                "metadata": {
                    "provider_mode": provider_mode,
                    "supervisor_model": supervisor_model,
                    "voice_provider_mode": sarvam_service.provider_mode,
                    "pending_confirmation": pending_confirmation,
                },
            },
        )

        # Optional TTS via Sarvam Bulbul (voice layer stays Sarvam!)
        tts_result: dict[str, Any] | None = None
        if include_tts:
            try:
                tts_result = await sarvam_service.synthesize_speech(reply_text, language_code=detected_lang)
            except SarvamServiceError as exc:
                tts_result = {"ok": False, "provider_mode": sarvam_service.provider_mode, "error": str(exc), "audio_base64": None}

        return {
            "ok": True,
            "conversation_id": conv_id,
            "language": detected_lang,
            "intent": intent,
            "reply": reply_text,
            "provider_mode": provider_mode,
            "supervisor_model": supervisor_model,
            "voice_provider_mode": sarvam_service.provider_mode,
            "data_mode": db_service.mode,
            "tool_calls": tool_events,
            "context_used": context,
            "pending_confirmation": pending_confirmation,
            "tts": tts_result,
        }

    async def _run_llm_supervisor(
        self,
        provider_mode: str,
        user: AuthUser,
        message: str,
        conv_id: str,
        context: dict[str, Any],
        language: str,
    ) -> tuple[str, str, list[dict[str, Any]], dict[str, Any] | None]:
        llm_client = gemini_service if provider_mode == "gemini_live" else sarvam_service
        system_prompt = build_supervisor_system_prompt(user, context, language)
        history = self._get_history(conv_id, limit=8)
        llm_messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
        for h in history:
            if h["role"] in ("user", "assistant"):
                llm_messages.append({"role": h["role"], "content": h["content"]})

        tools = get_openai_tool_schemas()
        tool_events: list[dict[str, Any]] = []
        intent = "GENERAL_COMPANY_QUERY"
        pending: dict[str, Any] | None = None

        for _ in range(4):
            resp = await llm_client.chat_completion(messages=llm_messages, tools=tools, tool_choice="auto")
            choice = (resp.get("choices") or [{}])[0]
            msg = choice.get("message") or {}
            tool_calls = msg.get("tool_calls") or []

            if not tool_calls:
                return (msg.get("content") or "Done.", intent, tool_events, pending)

            llm_messages.append(msg)
            for tc in tool_calls:
                fn = tc.get("function") or {}
                t_name = fn.get("name", "")
                raw_args = fn.get("arguments") or "{}"
                try:
                    t_args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                except json.JSONDecodeError:
                    t_args = {}

                # Gate sensitive actions for explicit confirmation
                if t_name in ("allocate_asset", "create_purchase_request"):
                    action_id = conv_id
                    pending = {
                        "id": action_id,
                        "tool_name": t_name,
                        "tool_args": t_args,
                        "label": f"Confirm {t_name.replace('_', ' ')}",
                        "summary": f"{t_name.replace('_', ' ').title()}: {json.dumps(t_args)}",
                    }
                    _PENDING_ACTIONS[action_id] = {**pending, "intent": t_name.upper(), "language": language}
                    result = {"ok": False, "requires_confirmation": True, "message": "Ask user to confirm before executing."}
                else:
                    result = execute_tool(t_name, t_args, user)
                    intent = self._intent_from_tool(t_name)

                tool_events.append({"tool": t_name, "args": t_args, "result": result})
                llm_messages.append({
                    "role": "tool",
                    "tool_call_id": tc.get("id", t_name),
                    "content": json.dumps(result, default=str),
                })

        return ("I completed checking your request.", intent, tool_events, pending)

    def _intent_from_tool(self, tool_name: str) -> str:
        return {
            "get_device_health": "DEVICE_HEALTH",
            "get_device_status": "DEVICE_HEALTH",
            "create_ticket": "TICKET_CREATION",
            "get_ticket_status": "TICKET_STATUS",
            "check_asset_availability": "INVENTORY_CHECK",
            "allocate_asset": "ASSET_ALLOCATION",
            "check_inventory": "INVENTORY_CHECK",
            "get_low_stock_items": "INVENTORY_CHECK",
            "create_purchase_request": "PURCHASE_REQUEST",
            "create_onboarding": "EMPLOYEE_ONBOARDING",
            "get_onboarding_status": "EMPLOYEE_ONBOARDING",
            "create_software_access_request": "SOFTWARE_ACCESS_REQUEST",
            "search_company_knowledge": "GENERAL_COMPANY_QUERY",
        }.get(tool_name, "GENERAL_COMPANY_QUERY")

    def _format_confirmed_action_reply(self, tool_name: str, result: dict[str, Any], language: str) -> str:
        if not result.get("ok"):
            err = result.get("error", "Unable to complete the action.")
            if language == "te-IN":
                return f"క్షమించండి, ఆ పని పూర్తి చేయలేకపోయాను: {err}"
            if language == "tenglish":
                return f"Sorry, aa action complete cheyyalekapoyanu: {err}"
            return f"Sorry, I could not complete that action: {err}"

        if tool_name == "create_ticket":
            tk = result["ticket"]
            tech = tk.get("technician_name")
            if language == "te-IN":
                return f"సరే! మీ కోసం IT support ticket {tk['ticket_number']} create చేశాను." + (f" దీనిని {tech} గారికి assign చేశాను." if tech else "")
            if language == "tenglish":
                return f"Done! Mee IT support ticket {tk['ticket_number']} create chesanu." + (f" {tech} ki assign chesanu." if tech else "")
            return (
                f"Done. I created support ticket {tk['ticket_number']} with {tk['priority']} priority."
                + (f" It has been assigned to {tech}." if tech else " It is queued for an administrator to assign a technician.")
            )

        if tool_name == "allocate_asset":
            if language == "te-IN":
                return f"మీకు {result.get('asset_name')} ({result.get('asset_tag')}) allocate చేయబడింది."
            if language == "tenglish":
                return f"Done! {result.get('asset_name')} ({result.get('asset_tag')}) meeku allocate chesanu."
            return f"Confirmed. {result.get('asset_name')} ({result.get('asset_tag')}) has been allocated to {result.get('assigned_to')}."

        if tool_name == "create_purchase_request":
            pr = result["purchase_request"]
            if language == "te-IN":
                return f"{pr['quantity']} {pr['item_name']} కోసం purchase request {pr['pr_number']} create చేశాను. Admin approval కోసం pending ఉంది."
            if language == "tenglish":
                return f"{pr['quantity']} {pr['item_name']} kosam purchase request {pr['pr_number']} create chesanu. Admin approval kosam queue ayyindi."
            return f"Purchase request {pr['pr_number']} for {pr['quantity']}x {pr['item_name']} has been submitted for Admin approval."

        return "Action completed successfully and recorded in the database."

    def _run_fallback_supervisor(
        self,
        user: AuthUser,
        message: str,
        conv_id: str,
        context: dict[str, Any],
        language: str,
    ) -> tuple[str, str, list[dict[str, Any]], dict[str, Any] | None]:
        lower = message.lower()
        events: list[dict[str, Any]] = []
        pending: dict[str, Any] | None = None

        # --- DEMO 2: HR Onboarding (cross-department workflow) ---
        if any(w in lower for w in ["onboard", "joining", "new hire", "new employee", "developers joining", "developers are joining"]):
            if not any(w in lower for w in ["available unnaya", "laptops available", "only check"]) or "onboard" in lower or "prepare" in lower:
                count = _extract_count(message, default=5 if "five" in lower or "5" in lower else 1)
                role = "Software Developer" if "dev" in lower else "New Employee"
                res = execute_tool("create_onboarding", {"count": count, "role_title": role, "department_name": "Engineering"}, user)
                events.append({"tool": "create_onboarding", "args": {"count": count, "role_title": role}, "result": res})
                if not res.get("ok"):
                    return (res.get("error", "Permission denied for onboarding."), "EMPLOYEE_ONBOARDING", events, None)

                shortage = res["laptop_shortage"]
                avail = res["laptops_available"]
                monitors = res["monitors_available"]
                if shortage > 0:
                    pending = {
                        "id": conv_id,
                        "tool_name": "create_purchase_request",
                        "tool_args": {
                            "item_name": "Developer Laptops (16GB/512GB)",
                            "category": "laptop",
                            "quantity": shortage,
                            "reason": f"Shortage for {count} {role}s joining {res['joining_date']} ({avail} available in stock).",
                        },
                        "label": f"Create Purchase Request ({shortage} Laptop{'s' if shortage > 1 else ''})",
                        "summary": f"Submit PR for {shortage} additional developer laptop(s) for Admin approval.",
                    }
                    _PENDING_ACTIONS[conv_id] = {**pending, "intent": "PURCHASE_REQUEST", "language": language}
                    reply = (
                        f"I prepared {res['count_created']} onboarding checklists and tracked software access requests for {res['joining_date']}. "
                        f"{avail} laptops and {monitors} monitors are currently available, so {shortage} additional laptop"
                        f"{'s are' if shortage > 1 else ' is'} required. Shall I prepare a purchase request for approval?"
                    )
                else:
                    reply = (
                        f"I prepared {res['count_created']} onboarding checklists for {res['joining_date']}. "
                        f"All required laptops are in stock ({avail} available, {monitors} monitors available)."
                    )
                return (reply, "EMPLOYEE_ONBOARDING", events, pending)

        # --- Software access request ---
        if any(w in lower for w in ["github", "jira", "slack", "figma", "aws", "software access"]):
            sw = next((s for s in ["GitHub", "Jira", "Slack", "Figma", "AWS", "Office VPN"] if s.lower() in lower), "Software")
            res = execute_tool("create_software_access_request", {"software_name": sw, "access_level": "standard", "justification": message}, user)
            events.append({"tool": "create_software_access_request", "args": {"software_name": sw}, "result": res})
            return (
                f"I logged a tracked {sw} access request for you. It is now pending IT Security approval.",
                "SOFTWARE_ACCESS_REQUEST",
                events,
                None,
            )

        # --- Explicit Telugu / English / Tenglish Ticket Creation (e.g. "నా laptop పని చేయడం లేదు. IT support కి ticket raise చేయి.") ---
        explicit_raise = any(w in lower for w in ["raise", "create ticket", "open ticket", "log ticket", "report issue", "ticket raise", "చేయి", "చేయండి", "ticket pettu"])
        if explicit_raise and any(w in lower for w in ["laptop", "ticket", "not working", "పని", "issue", "problem", "wifi", "vpn", "crash", "slow", "mouse", "keyboard", "monitor"]):
            cat = (
                "slow_performance" if "slow" in lower
                else "network" if any(w in lower for w in ["wifi", "internet", "vpn", "network"])
                else "app_crash" if "crash" in lower
                else "monitor" if "monitor" in lower
                else "peripherals" if any(w in lower for w in ["mouse", "keyboard"])
                else "laptop_boot" if any(w in lower for w in ["not working", "won't start", "పని చేయడం లేదు"])
                else "other"
            )
            dev_res = execute_tool("get_device_health", {}, user)
            events.append({"tool": "get_device_health", "args": {}, "result": dev_res})
            tk_res = execute_tool(
                "create_ticket",
                {
                    "title": f"{user.full_name}'s {cat.replace('_', ' ')} issue",
                    "description": message,
                    "category": cat,
                    "priority": "high" if cat in ("laptop_boot", "network") else "medium",
                },
                user,
            )
            events.append({"tool": "create_ticket", "args": {"category": cat}, "result": tk_res})
            tk = tk_res["ticket"]
            tech = tk.get("technician_name")
            if language == "te-IN":
                return (
                    f"సరే! మీ laptop సమస్యకు IT support ticket {tk['ticket_number']} create చేస్తున్నాను."
                    + (f" దీనిని {tech} గారికి assign చేశాను." if tech else " Admin assignment కోసం queue లో ఉంది."),
                    "TICKET_CREATION",
                    events,
                    None,
                )
            if language == "tenglish":
                return (
                    f"Sare! Mee problem ki IT support ticket {tk['ticket_number']} create chesanu."
                    + (f" {tech} ki assign chesanu." if tech else ""),
                    "TICKET_CREATION",
                    events,
                    None,
                )
            return (
                f"I created IT support ticket {tk['ticket_number']} ({tk['priority']} priority)."
                + (f" It has been assigned to {tech}." if tech else " No available technician matched, so an admin was notified."),
                "TICKET_CREATION",
                events,
                None,
            )

        # --- DEMO 1: "My laptop is slow again" (Context-aware diagnostic + offer ticket) ---
        if any(w in lower for w in ["slow", "hanging", "lagging", "sluggish", "laptop health", "my laptop", "device health", "ram", "cpu", "disk", "offline"]):
            if "offline" in lower and user.role in ("admin", "technician"):
                st_res = execute_tool("get_device_status", {}, user)
                events.append({"tool": "get_device_status", "args": {}, "result": st_res})
                offline = [d for d in st_res["devices"] if d["health_status"] == "offline"]
                if not offline:
                    return ("All registered devices are currently online.", "DEVICE_HEALTH", events, None)
                d = offline[0]
                return (
                    f"{len(offline)} registered device is currently offline: {d['hostname']} ({d['device_identifier']}). "
                    f"Its last heartbeat was received at {d['last_heartbeat']}.",
                    "DEVICE_HEALTH",
                    events,
                    None,
                )

            dev_res = execute_tool("get_device_health", {}, user)
            events.append({"tool": "get_device_health", "args": {}, "result": dev_res})
            tk_res = execute_tool("get_employee_tickets", {}, user)
            events.append({"tool": "get_employee_tickets", "args": {}, "result": tk_res})

            dev = dev_res.get("device")
            prior = tk_res.get("tickets") or []
            perf_prior = [t for t in prior if t["category"] == "slow_performance"]

            pending = {
                "id": conv_id,
                "tool_name": "create_ticket",
                "tool_args": {
                    "title": "Recurring laptop slow performance",
                    "description": f"Employee reported: {message}. RAM: {dev['ram_percent'] if dev else 'N/A'}%.",
                    "category": "slow_performance",
                    "priority": "high" if len(perf_prior) >= 1 else "medium",
                },
                "label": "Create IT Support Ticket",
                "summary": "Create a support ticket linked to your assigned device and assign the best technician.",
            }
            _PENDING_ACTIONS[conv_id] = {**pending, "intent": "TICKET_CREATION", "language": language}

            if dev:
                freshness = "latest" if dev.get("is_fresh") else "stale"
                reply = (
                    f"I found your assigned laptop {dev['asset_name'] or dev['hostname']}. "
                    f"Its {freshness} reported RAM utilization is {dev['ram_percent']}%, CPU is {dev['cpu_percent']}%, "
                    f"and health status is {dev['health_status']}. "
                    f"You have {len(perf_prior)} previous performance-related ticket{'s' if len(perf_prior) != 1 else ''}. "
                    f"Would you like me to create a new IT support ticket?"
                )
            else:
                reply = (
                    f"I couldn't find live monitoring telemetry linked to your profile, "
                    f"and you have {len(prior)} previous ticket{'s' if len(prior) != 1 else ''}. "
                    f"Would you like me to create a new IT support ticket?"
                )
            return (reply, "IT_SUPPORT", events, pending)

        # --- Previous ticket status ---
        if any(w in lower for w in ["previous ticket", "ticket status", "complaint", "my ticket", "tkt-"]):
            m = re.search(r"tkt-\d+", lower)
            t_num = m.group(0).upper() if m else None
            res = execute_tool("get_ticket_status", {"ticket_number": t_num}, user)
            events.append({"tool": "get_ticket_status", "args": {"ticket_number": t_num}, "result": res})
            tk = res.get("ticket")
            if not tk:
                return ("I couldn't find any matching tickets on your account.", "TICKET_STATUS", events, None)
            tech = tk.get("technician_name") or "unassigned"
            return (
                f"Your ticket {tk['ticket_number']} ({tk['title']}) is currently {tk['status'].replace('_', ' ')}, "
                f"with {tk['priority']} priority, assigned to {tech}.",
                "TICKET_STATUS",
                events,
                None,
            )

        # --- Extra monitor / Asset / Inventory check (English + Tenglish) ---
        if any(w in lower for w in ["monitor", "laptop", "headset", "keyboard", "mouse", "charger", "inventory", "stock"]):
            category = (
                "monitor" if "monitor" in lower
                else "laptop" if "laptop" in lower
                else "headset" if "headset" in lower
                else "keyboard" if "keyboard" in lower
                else "mouse" if "mouse" in lower
                else "charger" if "charger" in lower
                else None
            )
            if "low stock" in lower:
                res = execute_tool("get_low_stock_items", {}, user)
                events.append({"tool": "get_low_stock_items", "args": {}, "result": res})
                items = res.get("items") or []
                if not items:
                    return ("No inventory items are currently below minimum stock levels.", "INVENTORY_CHECK", events, None)
                names = ", ".join(f"{i['item_name']} ({i['quantity']} left)" for i in items[:4])
                return (f"{len(items)} items are low on stock: {names}.", "INVENTORY_CHECK", events, None)

            if category:
                res = execute_tool("check_asset_availability", {"category": category}, user)
                events.append({"tool": "check_asset_availability", "args": {"category": category}, "result": res})
                cnt = res["available_count"]
                if "extra" in lower or "need" in lower or "kavali" in lower or "request" in lower or "allocate" in lower:
                    if cnt > 0:
                        pending = {
                            "id": conv_id,
                            "tool_name": "allocate_asset",
                            "tool_args": {"category": category, "notes": f"Requested via voice: {message}"},
                            "label": f"Allocate 1 {category.title()}",
                            "summary": f"Allocate 1 available {category} to {user.full_name}.",
                        }
                        _PENDING_ACTIONS[conv_id] = {**pending, "intent": "ASSET_ALLOCATION", "language": language}
                    if language == "tenglish":
                        reply = (
                            f"Yes, inventory lo {cnt} {category}s available unnayi. Allocation request create cheyyala?"
                            if cnt > 0
                            else f"Currently {category}s stock lo levu. Purchase request create cheyyamantara?"
                        )
                    elif language == "te-IN":
                        reply = (
                            f"ప్రస్తుతం {cnt} {category}లు అందుబాటులో ఉన్నాయి. మీ కోసం allocation request create చేయమంటారా?"
                            if cnt > 0
                            else f"ప్రస్తుతం {category}లు stock లో లేవు."
                        )
                    else:
                        reply = (
                            f"I found {cnt} available {category}{'s' if cnt != 1 else ''}. Would you like me to allocate one to you?"
                            if cnt > 0
                            else f"There are currently no available {category}s in inventory."
                        )
                    return (reply, "ASSET_REQUEST", events, pending)

                if language == "tenglish":
                    return (
                        f"Currently {cnt} {category}s available unnayi.",
                        "INVENTORY_CHECK",
                        events,
                        None,
                    )
                return (
                    f"There {'is' if cnt == 1 else 'are'} currently {cnt} available {category}{'s' if cnt != 1 else ''} in live inventory.",
                    "INVENTORY_CHECK",
                    events,
                    None,
                )

            inv_res = execute_tool("check_inventory", {}, user)
            events.append({"tool": "check_inventory", "args": {}, "result": inv_res})
            summary = ", ".join(f"{i['item_name']}: {i['quantity']}" for i in inv_res.get("items", [])[:5])
            return (f"Live inventory summary — {summary}.", "INVENTORY_CHECK", events, None)

        # --- Policy / Company Knowledge Base ---
        kb_res = execute_tool("search_company_knowledge", {"query": message}, user)
        events.append({"tool": "search_company_knowledge", "args": {"query": message}, "result": kb_res})
        entries = kb_res.get("entries") or []
        if entries:
            top = entries[0]
            return (
                f"According to '{top['title']}': {top['content'][:300]}",
                "GENERAL_COMPANY_QUERY",
                events,
                None,
            )

        if language == "tenglish":
            return (
                "Nenu mee IT tickets, laptop health, monitor/laptop inventory, mariyu onboarding prepare cheyadam lo help cheyyagalanu. Meeku em kavali?",
                "GENERAL_COMPANY_QUERY",
                events,
                None,
            )
        if language == "te-IN":
            return (
                "నేను మీ IT tickets, device health, inventory, మరియు HR onboarding లో సహాయం చేయగలను. మీకు ఏమి సహాయం కావాలి?",
                "GENERAL_COMPANY_QUERY",
                events,
                None,
            )
        return (
            "I can help with IT support tickets, live laptop health checks, asset/inventory availability, "
            "monitor allocations, software access requests, and employee onboarding. What would you like to do?",
            "GENERAL_COMPANY_QUERY",
            events,
            None,
        )


supervisor_agent = SupervisorAgent()
