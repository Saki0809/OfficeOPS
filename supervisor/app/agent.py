"""Gemini-powered Supervisor Agent orchestrating reasoning, confirmation, and backend tools.

Architecture note (hackathon constraint):
Conversation history and pending confirmations live in the single-process
in-memory `SessionStore`. Run uvicorn with a single worker (`--workers 1`).
"""

from __future__ import annotations

import asyncio
import logging
import re
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Literal, Protocol

from google import genai
from google.genai import types

from app.backend_client import BackendClient
from app.config import Settings, get_settings
from app.prompts import build_system_prompt
from app.schemas import ActionStatus, AgentAction, ChatRequest, ChatResponse, Domain, Language
from app.session_store import PendingAction, SessionStore
from app.tools import (
    dispatch_tool,
    format_action_summary,
    get_gemini_tools,
    get_tool_spec,
)

logger = logging.getLogger(__name__)

ConfirmationDecision = Literal["confirm", "cancel", "ambiguous"]

# Normalized exact-phrase sets for deterministic multilingual confirmation handling.
_CONFIRM_PHRASES: frozenset[str] = frozenset(
    {
        # English
        "y",
        "yes",
        "yes please",
        "yes confirm",
        "yes proceed",
        "yeah",
        "yep",
        "yup",
        "ok",
        "okay",
        "sure",
        "confirm",
        "confirmed",
        "proceed",
        "please proceed",
        "go ahead",
        "submit",
        "do it",
        # Tenglish
        "avunu",
        "avnu",
        "ha",
        "haa",
        "sare",
        "ok cheyyi",
        "ok cheyyandi",
        "cheyyi",
        "cheyyandi",
        "avunu cheyyi",
        "avunu cheyyandi",
        "sare cheyyi",
        "sare cheyyandi",
        "submit cheyyi",
        "submit cheyyandi",
        "proceed cheyyi",
        "proceed cheyyandi",
        "raise cheyyi",
        "raise cheyyandi",
        "confirm cheyyi",
        "confirm cheyyandi",
        # Telugu script
        "అవును",
        "సరే",
        "ఓకే",
        "చేయి",
        "చేయండి",
        "అవును చేయండి",
        "సరే చేయండి",
        "సబ్మిట్ చేయండి",
        "నిర్ధారించండి",
    }
)

_CANCEL_PHRASES: frozenset[str] = frozenset(
    {
        # English
        "n",
        "no",
        "no thanks",
        "no cancel",
        "nope",
        "cancel",
        "cancelled",
        "stop",
        "abort",
        "never mind",
        "nevermind",
        "dont",
        "don't",
        "do not",
        "skip",
        # Tenglish
        "vaddu",
        "vaddhu",
        "oddu",
        "oddhu",
        "vaddu le",
        "cancel cheyyi",
        "cancel cheyyandi",
        "vaddu cancel cheyyi",
        "vaddu cancel cheyyandi",
        "aapandi",
        # Telugu script
        "వద్దు",
        "కాదు",
        "రద్దు",
        "రద్దు చేయండి",
        "ఆపండి",
    }
)

_TENGLISH_MARKERS: frozenset[str] = frozenset(
    {
        "avunu",
        "vaddu",
        "vaddhu",
        "naa",
        "naaku",
        "kavali",
        "cheyyi",
        "cheyyandi",
        "unda",
        "undi",
        "ledu",
        "avvatledu",
        "repu",
        "ivala",
        "sare",
        "em",
        "enti",
        "enno",
    }
)

_TELUGU_CHAR_RE = re.compile(r"[\u0C00-\u0C7F]")
_EDGE_PUNCT_RE = re.compile(r"^[\s.,!?;:\"'`~()\[\]{}]+|[\s.,!?;:\"'`~()\[\]{}]+$")
_HR_FALLBACK_WORD_RE = re.compile(
    r"\b("
    r"hr|human\s+resources?|leave|leaves|lv-\d+|"
    r"casual\s+leave|sick\s+leave|earned\s+leave|"
    r"wfh|work\s+from\s+home|reimbursement|holiday|holidays|"
    r"payroll|salary|payslip|attendance"
    r")\b",
    re.IGNORECASE,
)
_HR_FALLBACK_TELUGU_KEYWORDS: tuple[str, ...] = (
    "లీవ్",
    "లీవ్స్",
    "సెలవు",
    "సెలవులు",
    "వర్క్ ఫ్రమ్ హోమ్",
    "హెచ్ఆర్",
    "జీతం",
    "పేస్లిప్",
)


class GeminiNotConfiguredError(RuntimeError):
    """Raised when live Gemini execution is requested without GEMINI_API_KEY."""


class GeminiUpstreamError(RuntimeError):
    """Raised when the Gemini API call fails or returns an unusable response."""


class GeminiResponder(Protocol):
    """Minimal async interface allowing live Gemini or offline test fakes."""

    async def generate(
        self,
        *,
        model: str,
        contents: list[types.Content],
        config: types.GenerateContentConfig,
    ) -> Any:
        ...


class GoogleGenAIResponder:
    """Default Gemini responder using the official `google-genai` async SDK."""

    def __init__(self, *, api_key: str | None = None) -> None:
        self._explicit_api_key = api_key
        self._client: genai.Client | None = None

    def _get_client(self) -> genai.Client:
        api_key = (
            self._explicit_api_key
            if self._explicit_api_key is not None
            else get_settings().gemini_api_key
        )
        if not api_key or not api_key.strip():
            raise GeminiNotConfiguredError(
                "GEMINI_API_KEY is not configured. Set GEMINI_API_KEY in your environment "
                "or .env file to enable live Gemini reasoning."
            )
        if self._client is None:
            self._client = genai.Client(api_key=api_key.strip())
        return self._client

    async def generate(
        self,
        *,
        model: str,
        contents: list[types.Content],
        config: types.GenerateContentConfig,
    ) -> Any:
        client = self._get_client()
        try:
            return await client.aio.models.generate_content(
                model=model,
                contents=contents,
                config=config,
            )
        except GeminiNotConfiguredError:
            raise
        except Exception as exc:
            logger.warning("Gemini API request failed (%s).", exc.__class__.__name__)
            raise GeminiUpstreamError(
                f"Gemini model call failed ({exc.__class__.__name__})."
            ) from None


def normalize_message(message: str) -> str:
    """Normalize whitespace, casing, and outer/comma punctuation while keeping Telugu script."""
    cleaned = message.strip().lower().replace(",", " ")
    collapsed = " ".join(cleaned.split())
    return _EDGE_PUNCT_RE.sub("", collapsed)


def classify_confirmation(message: str) -> ConfirmationDecision:
    """Deterministically classify a reply to a pending confirmation prompt."""
    normalized = normalize_message(message)
    if normalized in _CONFIRM_PHRASES:
        return "confirm"
    if normalized in _CANCEL_PHRASES:
        return "cancel"
    return "ambiguous"


def resolve_language(requested: Language, message: str) -> Language:
    """Resolve `Language.AUTO` into a concrete language hint when clearly detectable."""
    if requested != Language.AUTO:
        return requested
    if _TELUGU_CHAR_RE.search(message):
        return Language.TE
    tokens = {normalize_message(tok) for tok in message.split()}
    if tokens & _TENGLISH_MARKERS:
        return Language.TENGLISH
    return Language.EN


def infer_hr_domain(message: str) -> Domain | None:
    """Detect HR intent independently of whether a matching HR tool exists."""
    if _HR_FALLBACK_WORD_RE.search(message):
        return Domain.HR
    if any(keyword in message for keyword in _HR_FALLBACK_TELUGU_KEYWORDS):
        return Domain.HR
    return None


def _extract_reference_id(data: dict[str, Any] | list[Any] | None) -> str | None:
    if isinstance(data, dict):
        for key in ("ticket_id", "request_id", "id"):
            val = data.get(key)
            if val:
                return str(val)
    return None


def _wrap_action_result(data: dict[str, Any] | list[Any] | None) -> dict[str, Any] | None:
    if data is None:
        return None
    if isinstance(data, dict):
        return data
    return {"items": data}


def _confirm_prompt_reply(language: Language, summary: str) -> str:
    if language == Language.TE:
        return f"దయచేసి నిర్ధారించండి: {summary}. ముందుకు వెళ్లాలా? అవును లేదా వద్దు అని చెప్పండి."
    if language == Language.TENGLISH:
        return f"Please confirm: {summary}. Proceed cheyyala? 'avunu' (yes) leda 'vaddu' (no) ani cheppandi."
    return f"Please confirm: {summary}. Should I proceed? Reply 'yes' to confirm or 'no' to cancel."


def _ambiguous_confirm_reply(language: Language, summary: str) -> str:
    if language == Language.TE:
        return f"నాకు స్పష్టంగా అర్థం కాలేదు. పెండింగ్ అభ్యర్థన: {summary}. దయచేసి 'అవును' లేదా 'వద్దు' అని చెప్పండి."
    if language == Language.TENGLISH:
        return f"Clear ga ardham kaaledu. Pending action: {summary}. Please 'avunu' (confirm) leda 'vaddu' (cancel) ani cheppandi."
    return f"I didn't catch a clear yes or no. Pending action: {summary}. Please reply 'yes' to confirm or 'no' to cancel."


def _cancelled_reply(language: Language, summary: str) -> str:
    if language == Language.TE:
        return f"సరే, ఈ అభ్యర్థనను రద్దు చేశాను: {summary}. ఎటువంటి మార్పు చేయలేదు."
    if language == Language.TENGLISH:
        return f"Okay, ee action cancel chesanu: {summary}. Backend lo emi submit cheyyaledu."
    return f"Okay, I cancelled this action: {summary}. Nothing was submitted to the backend."


def _confirmed_reply(language: Language, summary: str, ref_id: str | None) -> str:
    ref_suffix = f" (ID: {ref_id})" if ref_id else ""
    if language == Language.TE:
        return f"పూర్తయింది! మీ అభ్యర్థన బ్యాకెండ్‌లో నిర్ధారించబడింది: {summary}{ref_suffix}."
    if language == Language.TENGLISH:
        return f"Done! Backend lo confirm ayindi: {summary}{ref_suffix}."
    return f"Confirmed! Your request was completed by the backend: {summary}{ref_suffix}."


def _failed_reply(language: Language, summary: str, error: str | None) -> str:
    detail = error or "Unknown backend error."
    if language == Language.TE:
        return f"క్షమించండి, ఈ అభ్యర్థన విఫలమైంది: {summary}. కారణం: {detail}"
    if language == Language.TENGLISH:
        return f"Sorry, backend lo ee action fail ayindi: {summary}. Reason: {detail}"
    return f"Sorry, I could not complete this action: {summary}. Reason: {detail}"


def _loop_limit_reply(language: Language) -> str:
    if language == Language.TE:
        return "క్షమించండి, ఈ అభ్యర్థనను ప్రాసెస్ చేయడానికి ఎక్కువ దశలు పట్టాయి. దయచేసి మళ్లీ ప్రయత్నించండి."
    if language == Language.TENGLISH:
        return "Sorry, ee request process cheyyadaniki too many steps pattayi. Please konchem clear ga malli cheppandi."
    return "Sorry, I hit the tool-call limit before finishing this request. Please try rephrasing."


def _extract_parts(response: Any) -> tuple[list[Any], list[Any], str]:
    """Extract raw parts, function calls, and concatenated text from a Gemini response."""
    candidates = getattr(response, "candidates", None) or []
    parts: list[Any] = []
    if candidates and getattr(candidates[0], "content", None) is not None:
        parts = list(getattr(candidates[0].content, "parts", None) or [])

    function_calls = []
    text_chunks = []
    for part in parts:
        fc = getattr(part, "function_call", None)
        if fc is not None and getattr(fc, "name", None):
            function_calls.append(fc)
        part_text = getattr(part, "text", None)
        if part_text:
            text_chunks.append(part_text)

    if not text_chunks:
        fallback_text = getattr(response, "text", None)
        if isinstance(fallback_text, str) and fallback_text.strip():
            text_chunks.append(fallback_text.strip())

    return parts, function_calls, "\n".join(text_chunks).strip()


def _expired_confirm_reply(language: Language) -> str:
    if language == Language.TE:
        return "ఆ పెండింగ్ నిర్ధారణ గడువు ముగిసింది లేదా ఇప్పటికే ప్రాసెస్ చేయబడింది. ఏ చర్య తీసుకోలేదు. దయచేసి మీ అభ్యర్థనను మళ్లీ చెప్పండి."
    if language == Language.TENGLISH:
        return "Aa pending confirmation expire ayindi leda already handle ayindi. Backend lo emi submit cheyyaledu. Please mee request malli cheppandi."
    return "That pending confirmation expired or was already handled. No action was executed. Please submit your request again."


class _SessionLockManager:
    """Ref-counted per-`(employee_id, session_id)` asyncio locks with automatic cleanup."""

    def __init__(self) -> None:
        self._entries: dict[tuple[str, str], list[Any]] = {}

    @asynccontextmanager
    async def lock(self, employee_id: str, session_id: str) -> AsyncIterator[None]:
        key = (employee_id.strip(), session_id.strip())
        entry = self._entries.get(key)
        if entry is None:
            entry = [asyncio.Lock(), 0]
            self._entries[key] = entry
        entry[1] += 1
        session_lock: asyncio.Lock = entry[0]
        try:
            async with session_lock:
                yield
        finally:
            entry[1] -= 1
            if entry[1] == 0 and self._entries.get(key) is entry:
                del self._entries[key]


class SupervisorAgent:
    """Orchestrates multilingual reasoning, confirmation gating, and backend tool calls."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        backend_client: BackendClient | None = None,
        session_store: SessionStore | None = None,
        gemini_responder: GeminiResponder | None = None,
        max_tool_steps: int = 4,
    ) -> None:
        if max_tool_steps < 1:
            raise ValueError("max_tool_steps must be at least 1.")
        self.settings = settings or get_settings()
        self.backend_client = backend_client or BackendClient(
            base_url=self.settings.backend_base_url,
            timeout_seconds=self.settings.backend_timeout_seconds,
            use_mock=self.settings.use_mock_backend,
        )
        self.session_store = session_store or SessionStore(
            max_history=self.settings.session_max_history,
            ttl_minutes=self.settings.session_ttl_minutes,
        )
        self.gemini_responder: GeminiResponder = gemini_responder or GoogleGenAIResponder()
        self.model = self.settings.gemini_model
        self.max_tool_steps = max_tool_steps
        self._session_locks = _SessionLockManager()

    async def _handle_pending_confirmation(
        self,
        request: ChatRequest,
        language: Language,
        pending: PendingAction,
    ) -> ChatResponse:
        emp = request.employee_id
        sess = request.session_id
        decision = classify_confirmation(request.message)

        if decision == "ambiguous":
            reply = _ambiguous_confirm_reply(language, pending.summary)
            self.session_store.append_turn(emp, sess, "user", request.message, domain=pending.domain)
            self.session_store.append_turn(emp, sess, "model", reply, domain=pending.domain)
            return ChatResponse(
                session_id=sess,
                reply=reply,
                domain=pending.domain,
                language=language,
                actions=[
                    AgentAction(
                        tool=pending.tool,
                        arguments=dict(pending.arguments),
                        status=ActionStatus.PENDING_CONFIRMATION,
                    )
                ],
                requires_confirmation=True,
            )

        # Atomically pop so repeated/concurrent confirmations can never execute twice.
        popped = self.session_store.pop_pending_action(emp, sess)
        if popped is None:
            reply = _expired_confirm_reply(language)
            self.session_store.append_turn(emp, sess, "user", request.message, domain=Domain.GENERAL)
            self.session_store.append_turn(emp, sess, "model", reply, domain=Domain.GENERAL)
            return ChatResponse(
                session_id=sess,
                reply=reply,
                domain=Domain.GENERAL,
                language=language,
                actions=[],
                requires_confirmation=False,
            )

        if decision == "cancel":
            reply = _cancelled_reply(language, popped.summary)
            self.session_store.append_turn(emp, sess, "user", request.message, domain=popped.domain)
            self.session_store.append_turn(emp, sess, "model", reply, domain=popped.domain)
            return ChatResponse(
                session_id=sess,
                reply=reply,
                domain=popped.domain,
                language=language,
                actions=[
                    AgentAction(
                        tool=popped.tool,
                        arguments=dict(popped.arguments),
                        status=ActionStatus.SKIPPED,
                    )
                ],
                requires_confirmation=False,
            )

        # decision == "confirm": execute using the preserved idempotency key.
        backend_result = await dispatch_tool(
            popped.tool,
            popped.arguments,
            employee_id=emp,
            backend_client=self.backend_client,
            confirmed=True,
            idempotency_key=popped.idempotency_key,
        )

        if backend_result["ok"] is True and backend_result["status"] == "confirmed":
            ref_id = _extract_reference_id(backend_result.get("data"))
            reply = _confirmed_reply(language, popped.summary, ref_id)
            action = AgentAction(
                tool=popped.tool,
                arguments=dict(popped.arguments),
                status=ActionStatus.CONFIRMED,
                result=_wrap_action_result(backend_result.get("data")),
            )
        else:
            reply = _failed_reply(language, popped.summary, backend_result.get("error"))
            action = AgentAction(
                tool=popped.tool,
                arguments=dict(popped.arguments),
                status=ActionStatus.FAILED,
                error=backend_result.get("error"),
            )

        self.session_store.append_turn(emp, sess, "user", request.message, domain=popped.domain)
        self.session_store.append_turn(emp, sess, "model", reply, domain=popped.domain)
        return ChatResponse(
            session_id=sess,
            reply=reply,
            domain=popped.domain,
            language=language,
            actions=[action],
            requires_confirmation=False,
        )

    def _build_initial_contents(self, employee_id: str, session_id: str, message: str) -> list[types.Content]:
        contents: list[types.Content] = []
        for turn in self.session_store.get_history(employee_id, session_id):
            contents.append(
                types.Content(
                    role=turn.role,
                    parts=[types.Part.from_text(text=turn.content)],
                )
            )
        contents.append(
            types.Content(
                role="user",
                parts=[types.Part.from_text(text=message)],
            )
        )
        return contents

    async def handle_chat(self, request: ChatRequest) -> ChatResponse:
        """Process one employee turn with per-session locking, confirmation gating, and Gemini routing."""
        emp = request.employee_id
        sess = request.session_id
        async with self._session_locks.lock(emp, sess):
            return await self._handle_chat_locked(request)

    async def _handle_chat_locked(self, request: ChatRequest) -> ChatResponse:
        emp = request.employee_id
        sess = request.session_id
        language = resolve_language(request.language, request.message)

        # 1. Handle live pending confirmation deterministically BEFORE calling Gemini.
        pending = self.session_store.get_pending_action(emp, sess)
        if pending is not None:
            return await self._handle_pending_confirmation(request, language, pending)

        # 2. Build Gemini request with multilingual prompt, history, and disabled AFC.
        system_prompt = build_system_prompt(
            language=language,
            channel=request.channel,
            employee_id=emp,
        )
        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            tools=get_gemini_tools(),
            temperature=0.2,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )
        contents = self._build_initial_contents(emp, sess, request.message)

        actions_taken: list[AgentAction] = []
        detected_domain = Domain.GENERAL

        # 3. Bounded function-calling loop supporting sequential tool calls.
        for _ in range(self.max_tool_steps):
            response = await self.gemini_responder.generate(
                model=self.model,
                contents=contents,
                config=config,
            )
            parts, function_calls, text_reply = _extract_parts(response)

            if not function_calls:
                if detected_domain == Domain.GENERAL:
                    fallback_domain = infer_hr_domain(request.message)
                    if fallback_domain is not None:
                        detected_domain = fallback_domain
                reply = text_reply or "I couldn't generate a response. Please rephrase your request."
                self.session_store.append_turn(emp, sess, "user", request.message, domain=detected_domain)
                self.session_store.append_turn(emp, sess, "model", reply, domain=detected_domain)
                return ChatResponse(
                    session_id=sess,
                    reply=reply,
                    domain=detected_domain,
                    language=language,
                    actions=actions_taken,
                    requires_confirmation=False,
                )

            # Record the model's function-call turn safely before sending tool results.
            # Preserve real SDK `types.Part` instances intact (e.g., Gemini 2.5 thought signatures).
            safe_model_parts: list[types.Part] = []
            for p in parts:
                if isinstance(p, types.Part):
                    safe_model_parts.append(p)
                    continue
                p_fc = getattr(p, "function_call", None)
                if p_fc is not None and getattr(p_fc, "name", None):
                    p_args = getattr(p_fc, "args", None)
                    safe_fc_args: dict[str, Any] = dict(p_args) if isinstance(p_args, dict) else {}
                    safe_model_parts.append(
                        types.Part.from_function_call(name=str(p_fc.name), args=safe_fc_args)
                    )
                elif getattr(p, "text", None):
                    safe_model_parts.append(types.Part.from_text(text=str(p.text)))
            contents.append(types.Content(role="model", parts=safe_model_parts))
            function_response_parts: list[types.Part] = []

            for fc in function_calls:
                tool_name = str(fc.name)
                raw_args_obj = getattr(fc, "args", None)
                if raw_args_obj is None:
                    raw_args: Any = {}
                elif isinstance(raw_args_obj, dict):
                    raw_args = dict(raw_args_obj)
                else:
                    try:
                        raw_args = dict(raw_args_obj)
                    except (TypeError, ValueError):
                        raw_args = raw_args_obj
                spec = get_tool_spec(tool_name)
                if spec is not None:
                    detected_domain = spec.domain

                # Always call with confirmed=False here so Python enforces confirmation for ALL writes.
                tool_result = await dispatch_tool(
                    tool_name,
                    raw_args,
                    employee_id=emp,
                    backend_client=self.backend_client,
                    confirmed=False,
                )

                if tool_result["status"] == "confirmation_required" and spec is not None:
                    data = tool_result["data"]
                    summary = data["summary"]
                    validated_args = data["arguments"]
                    self.session_store.set_pending_action(
                        emp,
                        sess,
                        tool=spec.name,
                        domain=spec.domain,
                        arguments=validated_args,
                        summary=summary,
                    )
                    actions_taken.append(
                        AgentAction(
                            tool=spec.name,
                            arguments=validated_args,
                            status=ActionStatus.PENDING_CONFIRMATION,
                        )
                    )
                    reply = _confirm_prompt_reply(language, summary)
                    self.session_store.append_turn(emp, sess, "user", request.message, domain=spec.domain)
                    self.session_store.append_turn(emp, sess, "model", reply, domain=spec.domain)
                    return ChatResponse(
                        session_id=sess,
                        reply=reply,
                        domain=spec.domain,
                        language=language,
                        actions=actions_taken,
                        requires_confirmation=True,
                    )

                # Record read/error action result honestly from actual backend response.
                safe_args = raw_args if isinstance(raw_args, dict) else {}
                if tool_result["ok"] is True and tool_result["status"] == "confirmed":
                    actions_taken.append(
                        AgentAction(
                            tool=tool_name,
                            arguments=safe_args,
                            status=ActionStatus.CONFIRMED,
                            result=_wrap_action_result(tool_result.get("data")),
                        )
                    )
                else:
                    actions_taken.append(
                        AgentAction(
                            tool=tool_name,
                            arguments=safe_args,
                            status=ActionStatus.FAILED,
                            error=tool_result.get("error"),
                        )
                    )

                function_response_parts.append(
                    types.Part.from_function_response(
                        name=tool_name,
                        response=tool_result,
                    )
                )

            contents.append(types.Content(role="user", parts=function_response_parts))

        # Bounded loop exhausted — report honestly without fabricating success.
        reply = _loop_limit_reply(language)
        self.session_store.append_turn(emp, sess, "user", request.message, domain=detected_domain)
        self.session_store.append_turn(emp, sess, "model", reply, domain=detected_domain)
        return ChatResponse(
            session_id=sess,
            reply=reply,
            domain=detected_domain,
            language=language,
            actions=actions_taken,
            requires_confirmation=False,
        )
