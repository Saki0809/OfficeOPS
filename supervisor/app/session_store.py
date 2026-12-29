"""In-memory conversation session store with TTL and pending confirmation state.

Sessions are keyed by `(employee_id, session_id)` so two employees can never
read or overwrite each other's context even if they reuse the same session ID.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal
from uuid import uuid4

from app.config import get_settings
from app.schemas import Domain

MessageRole = Literal["user", "model"]


@dataclass(frozen=True)
class ConversationTurn:
    """Single message turn stored inside a session's context window."""

    role: MessageRole
    content: str
    domain: Domain | None = None
    created_at: float = 0.0


@dataclass(frozen=True)
class PendingAction:
    """A validated write tool call waiting for explicit employee confirmation."""

    tool: str
    domain: Domain
    arguments: dict[str, Any]
    summary: str
    created_at: float
    expires_at: float
    idempotency_key: str = field(default_factory=lambda: str(uuid4()))

    def is_expired(self, now: float) -> bool:
        """Return True if this pending confirmation action has gone stale."""
        return now >= self.expires_at


@dataclass
class SessionState:
    """Mutable internal state for one `(employee_id, session_id)` conversation."""

    employee_id: str
    session_id: str
    created_at: float
    last_active_at: float
    history: list[ConversationTurn] = field(default_factory=list)
    pending_action: PendingAction | None = None


class SessionStore:
    """TTL-aware in-memory store for conversation history and pending confirmations."""

    def __init__(
        self,
        *,
        max_history: int | None = None,
        ttl_minutes: int | None = None,
        pending_ttl_seconds: float | None = None,
        clock: Callable[[], float] | None = None,
    ) -> None:
        settings = get_settings()
        self.max_history = settings.session_max_history if max_history is None else max_history
        effective_ttl_minutes = settings.session_ttl_minutes if ttl_minutes is None else ttl_minutes
        if self.max_history < 1:
            raise ValueError("max_history must be at least 1.")
        if effective_ttl_minutes <= 0:
            raise ValueError("ttl_minutes must be greater than 0.")

        self.ttl_seconds: float = effective_ttl_minutes * 60.0
        default_pending_ttl = min(self.ttl_seconds, 600.0)  # Default 10 min, never exceeds session TTL.
        self.pending_ttl_seconds: float = (
            default_pending_ttl if pending_ttl_seconds is None else pending_ttl_seconds
        )
        if self.pending_ttl_seconds <= 0:
            raise ValueError("pending_ttl_seconds must be greater than 0.")

        self._clock: Callable[[], float] = clock or time.monotonic
        self._sessions: dict[tuple[str, str], SessionState] = {}

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _make_key(employee_id: str, session_id: str) -> tuple[str, str]:
        emp = employee_id.strip()
        sess = session_id.strip()
        if not emp or not sess:
            raise ValueError("employee_id and session_id must be non-empty strings.")
        return (emp, sess)

    def _is_session_expired(self, session: SessionState, now: float) -> bool:
        return (now - session.last_active_at) >= self.ttl_seconds

    def _prune_stale_pending(self, session: SessionState, now: float) -> None:
        if session.pending_action is not None and session.pending_action.is_expired(now):
            session.pending_action = None

    def _get_live_session(
        self, employee_id: str, session_id: str, now: float
    ) -> SessionState | None:
        key = self._make_key(employee_id, session_id)
        session = self._sessions.get(key)
        if session is None:
            return None
        if self._is_session_expired(session, now):
            del self._sessions[key]
            return None
        self._prune_stale_pending(session, now)
        return session

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def cleanup_expired(self) -> int:
        """Remove all expired sessions and clear stale pending actions.

        Returns the number of deleted sessions.
        """
        now = self._clock()
        expired_keys = [
            key
            for key, session in self._sessions.items()
            if self._is_session_expired(session, now)
        ]
        for key in expired_keys:
            del self._sessions[key]
        for session in self._sessions.values():
            self._prune_stale_pending(session, now)
        return len(expired_keys)

    def get(self, employee_id: str, session_id: str) -> SessionState | None:
        """Return a live session without refreshing its TTL, or None if missing/expired."""
        now = self._clock()
        return self._get_live_session(employee_id, session_id, now)

    def get_or_create(self, employee_id: str, session_id: str) -> SessionState:
        """Return an active session or create a fresh one if absent or expired."""
        now = self._clock()
        self.cleanup_expired()
        key = self._make_key(employee_id, session_id)
        session = self._sessions.get(key)
        if session is None:
            session = SessionState(
                employee_id=key[0],
                session_id=key[1],
                created_at=now,
                last_active_at=now,
            )
            self._sessions[key] = session
        else:
            session.last_active_at = now
        return session

    def append_turn(
        self,
        employee_id: str,
        session_id: str,
        role: MessageRole,
        content: str,
        *,
        domain: Domain | None = None,
    ) -> ConversationTurn:
        """Append a message turn and enforce the sliding context window."""
        if role not in ("user", "model"):
            raise ValueError(f"Unsupported role '{role}'. Expected 'user' or 'model'.")
        text = content.strip()
        if not text:
            raise ValueError("Conversation turn content must not be empty.")

        session = self.get_or_create(employee_id, session_id)
        turn = ConversationTurn(
            role=role,
            content=text,
            domain=domain,
            created_at=session.last_active_at,
        )
        session.history.append(turn)
        if len(session.history) > self.max_history:
            session.history = session.history[-self.max_history :]
        return turn

    def get_history(self, employee_id: str, session_id: str) -> list[ConversationTurn]:
        """Return a copy of the session's conversation history, or empty if expired."""
        session = self.get(employee_id, session_id)
        if session is None:
            return []
        return list(session.history)

    def set_pending_action(
        self,
        employee_id: str,
        session_id: str,
        *,
        tool: str,
        domain: Domain,
        arguments: dict[str, Any],
        summary: str,
        idempotency_key: str | None = None,
        ttl_seconds: float | None = None,
    ) -> PendingAction:
        """Stage a validated write action awaiting explicit employee confirmation."""
        session = self.get_or_create(employee_id, session_id)
        now = session.last_active_at
        effective_ttl = self.pending_ttl_seconds if ttl_seconds is None else ttl_seconds
        if effective_ttl <= 0:
            raise ValueError("Pending action ttl_seconds must be greater than 0.")
        action = PendingAction(
            tool=tool,
            domain=domain,
            arguments=dict(arguments),
            summary=summary.strip(),
            created_at=now,
            expires_at=now + effective_ttl,
            idempotency_key=(idempotency_key or "").strip() or str(uuid4()),
        )
        session.pending_action = action
        return action

    def get_pending_action(self, employee_id: str, session_id: str) -> PendingAction | None:
        """Return the active pending confirmation action, or None if missing/stale."""
        session = self.get(employee_id, session_id)
        if session is None:
            return None
        return session.pending_action

    def pop_pending_action(self, employee_id: str, session_id: str) -> PendingAction | None:
        """Atomically retrieve and clear a live pending action (prevents double execution)."""
        session = self.get(employee_id, session_id)
        if session is None or session.pending_action is None:
            return None
        action = session.pending_action
        session.pending_action = None
        session.last_active_at = self._clock()
        return action

    def clear_pending_action(self, employee_id: str, session_id: str) -> None:
        """Clear any pending confirmation action for a session."""
        session = self.get(employee_id, session_id)
        if session is not None:
            session.pending_action = None

    def delete_session(self, employee_id: str, session_id: str) -> bool:
        """Delete a session explicitly. Returns True if it existed."""
        key = self._make_key(employee_id, session_id)
        return self._sessions.pop(key, None) is not None

    def active_session_count(self) -> int:
        """Purge expired sessions and return the count of currently active sessions."""
        self.cleanup_expired()
        return len(self._sessions)
