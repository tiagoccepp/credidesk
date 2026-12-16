"""Dual-TTL session memory manager and token-budgeted context window assembler."""

from __future__ import annotations

import json
import math
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from backend.app.config import Settings
from backend.app.db import Database
from backend.app.schemas import ACTIVE_TASK_STATES, FSMState, MemoryTrace
from backend.app.security.checkpoint import sign_session_checkpoint, verify_session_checkpoint
from backend.app.security.pii import mask_pii

MAX_WINDOW_TURNS = 6


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, math.ceil(len(text) / 3.8))


def compact_turns_into_summary(
    existing_summary: str,
    evicted_turns: list[dict[str, str]],
    *,
    max_tokens: int,
) -> str:
    """Deterministically compact evicted turns into a bounded, PII-masked rolling summary."""
    lines: list[str] = [ln.strip() for ln in existing_summary.splitlines() if ln.strip()]
    for turn in evicted_turns:
        role_tag = "Cliente" if turn.get("role") == "user" else "Agente"
        masked = mask_pii(str(turn.get("content", ""))).masked_text
        cleaned = " ".join(masked.split())[:100]
        if not cleaned:
            continue
        entry = f"- {role_tag}: {cleaned}"
        if not lines or lines[-1] != entry:
            lines.append(entry)

    # Keep the newest summary lines within max_tokens.
    while lines and estimate_tokens("\n".join(lines)) > max_tokens:
        lines.pop(0)
    return "\n".join(lines)


@dataclass
class SessionRecord:
    session_id: str
    fsm_state: FSMState
    pending_intent: str | None
    verified_customer_id: str | None
    auth_expires_at: float
    pinned_slots: dict[str, Any] = field(default_factory=dict)
    turns: list[dict[str, str]] = field(default_factory=list)
    rolling_summary: str = ""
    created_at: float = 0.0
    last_activity_at: float = 0.0
    auth_verified: bool = False


@dataclass(frozen=True, slots=True)
class AssembledContext:
    pinned_slots: dict[str, Any]
    recent_turns: list[dict[str, str]]
    rolling_summary: str
    rolling_summary_tokens: int
    turns_in_window: int
    turns_dropped: int
    tokens_used: int
    token_budget: int
    rendered_summary: str


class MemoryManager:
    """Manages session expiry (idle / active-task / 24h hard cap) and strict context budgets."""

    def __init__(
        self,
        db: Database,
        settings: Settings,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.db = db
        self.settings = settings
        self.clock = clock or time.time

    def _effective_ttl(self, fsm_state: str) -> tuple[int, Literal["idle_30m", "active_task_120m"]]:
        if fsm_state in ACTIVE_TASK_STATES:
            return self.settings.session_active_task_ttl_seconds, "active_task_120m"
        return self.settings.session_idle_ttl_seconds, "idle_30m"

    def _purge_session(self, session_id: str) -> None:
        self.db.execute_write("DELETE FROM sessions WHERE session_id = ?", (session_id,))
        self.db.execute_write("DELETE FROM auth_challenges WHERE session_id = ?", (session_id,))

    def get_or_create(self, session_id: str) -> SessionRecord:
        now = self.clock()
        row = self.db.fetch_one("SELECT * FROM sessions WHERE session_id = ?", (session_id,))
        if row is not None:
            hard_age = now - float(row["created_at"])
            idle_age = now - float(row["last_activity_at"])
            ttl_seconds, _ = self._effective_ttl(row["fsm_state"])

            if hard_age >= self.settings.session_max_lifetime_seconds or idle_age >= ttl_seconds:
                self._purge_session(session_id)
                row = None

        if row is None:
            self.db.execute_write(
                """
                INSERT INTO sessions (
                    session_id, fsm_state, pending_intent, verified_customer_id,
                    auth_expires_at, pinned_slots_json, turns_json, rolling_summary,
                    created_at, last_activity_at
                ) VALUES (?, 'IDLE', NULL, NULL, 0, '{}', '[]', '', ?, ?)
                """,
                (session_id, now, now),
            )
            return SessionRecord(
                session_id=session_id,
                fsm_state="IDLE",
                pending_intent=None,
                verified_customer_id=None,
                auth_expires_at=0.0,
                pinned_slots={},
                turns=[],
                rolling_summary="",
                created_at=now,
                last_activity_at=now,
                auth_verified=False,
            )

        verified_customer_id = row["verified_customer_id"]
        auth_expires_at = float(row["auth_expires_at"])
        fsm_state: FSMState = row["fsm_state"]
        auth_verified = bool(verified_customer_id and now < auth_expires_at)

        # Revoke expired financial auth independently of conversational continuity.
        if verified_customer_id and not auth_verified:
            verified_customer_id = None
            auth_expires_at = 0.0
            if fsm_state == "AUTHENTICATED":
                fsm_state = "IDLE"
            self.db.execute_write(
                """
                UPDATE sessions
                SET verified_customer_id = NULL, auth_expires_at = 0, fsm_state = ?
                WHERE session_id = ?
                """,
                (fsm_state, session_id),
            )

        return SessionRecord(
            session_id=session_id,
            fsm_state=fsm_state,
            pending_intent=row["pending_intent"],
            verified_customer_id=verified_customer_id,
            auth_expires_at=auth_expires_at,
            pinned_slots=json.loads(row["pinned_slots_json"]),
            turns=json.loads(row["turns_json"]),
            rolling_summary=str(row["rolling_summary"] or ""),
            created_at=float(row["created_at"]),
            last_activity_at=float(row["last_activity_at"]),
            auth_verified=auth_verified,
        )

    def reset_session(self, session_id: str) -> SessionRecord:
        self._purge_session(session_id)
        return self.get_or_create(session_id)

    def export_checkpoint(self, session_id: str) -> str:
        """Sign current redacted session + hashed OTP challenge for serverless continuity."""
        session = self.get_or_create(session_id)
        ch = self.db.fetch_one(
            "SELECT customer_id, otp_hash, salt, attempts, locked, expires_at "
            "FROM auth_challenges WHERE session_id = ?",
            (session_id,),
        )
        challenge_payload: dict[str, Any] | None = None
        if ch is not None and self.clock() < float(ch["expires_at"]):
            challenge_payload = {
                "customer_id": ch["customer_id"],
                "otp_hash": ch["otp_hash"],
                "salt": ch["salt"],
                "attempts": int(ch["attempts"]),
                "locked": int(ch["locked"]),
                "expires_at": float(ch["expires_at"]),
            }

        payload = {
            "v": 1,
            "session_id": session.session_id,
            "fsm_state": session.fsm_state,
            "pending_intent": session.pending_intent,
            "verified_customer_id": session.verified_customer_id,
            "auth_expires_at": session.auth_expires_at,
            "pinned_slots": session.pinned_slots,
            "turns": session.turns[-10:],
            "rolling_summary": session.rolling_summary[:1200],
            "created_at": session.created_at,
            "last_activity_at": session.last_activity_at,
            "auth_challenge": challenge_payload,
        }
        return sign_session_checkpoint(payload, self.settings.effective_signing_key)

    def hydrate_from_checkpoint(self, session_id: str, token: str | None) -> bool:
        """Restore session from a verified HMAC checkpoint if SQLite is cold or stale."""
        if not token:
            return False
        data = verify_session_checkpoint(
            token,
            self.settings.effective_signing_key,
            expected_session_id=session_id,
        )
        if data is None:
            return False

        now = self.clock()
        created_at = float(data.get("created_at", 0.0))
        last_activity_at = float(data.get("last_activity_at", 0.0))
        fsm_state = str(data.get("fsm_state", "IDLE"))
        ttl_seconds, _ = self._effective_ttl(fsm_state)

        if created_at <= 0 or last_activity_at <= 0:
            return False
        if (now - created_at) >= self.settings.session_max_lifetime_seconds:
            return False
        if (now - last_activity_at) >= ttl_seconds:
            return False

        existing = self.db.fetch_one(
            "SELECT last_activity_at FROM sessions WHERE session_id = ?", (session_id,)
        )
        if existing is not None and float(existing["last_activity_at"]) >= last_activity_at:
            return False

        verified_customer_id = data.get("verified_customer_id")
        auth_expires_at = float(data.get("auth_expires_at", 0.0))
        if verified_customer_id and now >= auth_expires_at:
            verified_customer_id = None
            auth_expires_at = 0.0
            if fsm_state == "AUTHENTICATED":
                fsm_state = "IDLE"

        raw_turns = data.get("turns", [])
        safe_turns: list[dict[str, str]] = []
        if isinstance(raw_turns, list):
            for t in raw_turns[-10:]:
                if isinstance(t, dict) and t.get("role") in {"user", "assistant"}:
                    safe_turns.append(
                        {
                            "role": str(t["role"]),
                            "content": mask_pii(str(t.get("content", ""))).masked_text[:600],
                        }
                    )

        pinned_slots = data.get("pinned_slots", {})
        if not isinstance(pinned_slots, dict):
            pinned_slots = {}

        raw_summary = str(data.get("rolling_summary", "") or "")
        safe_summary = mask_pii(raw_summary).masked_text[:1200] if raw_summary else ""

        self.db.execute_write(
            """
            INSERT OR REPLACE INTO sessions (
                session_id, fsm_state, pending_intent, verified_customer_id,
                auth_expires_at, pinned_slots_json, turns_json, rolling_summary,
                created_at, last_activity_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                fsm_state,
                data.get("pending_intent"),
                verified_customer_id,
                auth_expires_at,
                json.dumps(pinned_slots, ensure_ascii=False),
                json.dumps(safe_turns, ensure_ascii=False),
                safe_summary,
                created_at,
                last_activity_at,
            ),
        )

        ch = data.get("auth_challenge")
        if isinstance(ch, dict) and now < float(ch.get("expires_at", 0.0)):
            self.db.execute_write(
                """
                INSERT OR REPLACE INTO auth_challenges (
                    session_id, customer_id, otp_hash, salt, attempts, locked, expires_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    str(ch["customer_id"]),
                    str(ch["otp_hash"]),
                    str(ch["salt"]),
                    int(ch.get("attempts", 0)),
                    int(ch.get("locked", 0)),
                    float(ch["expires_at"]),
                ),
            )
        return True

    def append_turn(
        self, session_id: str, role: Literal["user", "assistant"], content: str
    ) -> None:
        session = self.get_or_create(session_id)
        # Never persist raw PII in conversational history.
        sanitized = mask_pii(content).masked_text
        turns = list(session.turns)
        turns.append({"role": role, "content": sanitized[:600]})
        rolling_summary = session.rolling_summary
        # Compact turns evicted past the 20-turn storage bound into the rolling summary.
        if len(turns) > 20:
            evicted = turns[:-20]
            turns = turns[-20:]
            summary_budget = max(48, int(self.settings.context_token_budget * 0.25))
            rolling_summary = compact_turns_into_summary(
                rolling_summary, evicted, max_tokens=summary_budget
            )
        now = self.clock()
        self.db.execute_write(
            "UPDATE sessions SET turns_json = ?, rolling_summary = ?, last_activity_at = ? "
            "WHERE session_id = ?",
            (json.dumps(turns, ensure_ascii=False), rolling_summary, now, session_id),
        )

    def update_state(
        self,
        session_id: str,
        *,
        fsm_state: FSMState | None = None,
        pending_intent: str | None = None,
        clear_pending_intent: bool = False,
        pinned_slots: dict[str, Any] | None = None,
        verified_customer_id: str | None = None,
        auth_expires_at: float | None = None,
        revoke_auth: bool = False,
    ) -> SessionRecord:
        session = self.get_or_create(session_id)
        new_state = fsm_state if fsm_state is not None else session.fsm_state
        new_pending = None if clear_pending_intent else (
            pending_intent if pending_intent is not None else session.pending_intent
        )
        new_slots = dict(session.pinned_slots)
        if pinned_slots is not None:
            new_slots = dict(pinned_slots)

        if revoke_auth:
            new_customer = None
            new_auth_exp = 0.0
        else:
            new_customer = (
                verified_customer_id
                if verified_customer_id is not None
                else session.verified_customer_id
            )
            new_auth_exp = (
                auth_expires_at if auth_expires_at is not None else session.auth_expires_at
            )

        now = self.clock()
        self.db.execute_write(
            """
            UPDATE sessions
            SET fsm_state = ?, pending_intent = ?, verified_customer_id = ?,
                auth_expires_at = ?, pinned_slots_json = ?, last_activity_at = ?
            WHERE session_id = ?
            """,
            (
                new_state,
                new_pending,
                new_customer,
                new_auth_exp,
                json.dumps(new_slots, ensure_ascii=False),
                now,
                session_id,
            ),
        )
        return self.get_or_create(session_id)

    def assemble_context(self, session_id: str) -> AssembledContext:
        session = self.get_or_create(session_id)
        budget = self.settings.context_token_budget

        working_state = {
            "fsm_state": session.fsm_state,
            "auth_verified": session.auth_verified,
            "pending_intent": session.pending_intent,
            "slots": session.pinned_slots,
        }
        state_str = json.dumps(working_state, ensure_ascii=False)
        tokens_used = estimate_tokens(state_str)

        candidates = session.turns[-MAX_WINDOW_TURNS:]
        older_turns = (
            session.turns[:-MAX_WINDOW_TURNS] if len(session.turns) > MAX_WINDOW_TURNS else []
        )
        dropped = len(older_turns)

        summary_budget = max(48, int(budget * 0.25))
        effective_summary = session.rolling_summary
        if older_turns:
            effective_summary = compact_turns_into_summary(
                effective_summary, older_turns, max_tokens=summary_budget
            )

        summary_tokens = estimate_tokens(effective_summary) if effective_summary else 0
        if summary_tokens > 0 and tokens_used + summary_tokens <= budget:
            tokens_used += summary_tokens
        else:
            effective_summary = ""
            summary_tokens = 0

        selected: list[dict[str, str]] = []
        overflow_turns: list[dict[str, str]] = []
        for turn in reversed(candidates):
            t_cost = estimate_tokens(f"{turn['role']}: {turn['content']}")
            if tokens_used + t_cost > budget:
                dropped += 1
                overflow_turns.append(turn)
                continue
            selected.append(turn)
            tokens_used += t_cost

        selected.reverse()
        if overflow_turns and summary_tokens == 0:
            overflow_turns.reverse()
            rem = max(0, budget - tokens_used)
            cap = min(summary_budget, rem)
            if cap >= 24:
                effective_summary = compact_turns_into_summary(
                    session.rolling_summary, overflow_turns, max_tokens=cap
                )
                summary_tokens = estimate_tokens(effective_summary) if effective_summary else 0
                tokens_used += summary_tokens

        sections = [state_str]
        if effective_summary:
            sections.append(f"Resumen previo (compactado):\n{effective_summary}")
        if selected:
            history_lines = "\n".join(
                f"{t['role']}: {t['content'][:220]}" for t in selected
            )
            sections.append(f"Recent conversation (redacted):\n{history_lines}")
        rendered_summary = "\n".join(sections)

        return AssembledContext(
            pinned_slots=dict(session.pinned_slots),
            recent_turns=selected,
            rolling_summary=effective_summary,
            rolling_summary_tokens=summary_tokens,
            turns_in_window=len(selected),
            turns_dropped=dropped,
            tokens_used=tokens_used,
            token_budget=budget,
            rendered_summary=rendered_summary,
        )

    def build_trace(
        self, session_id: str, *, checkpoint_hydrated: bool = False
    ) -> MemoryTrace:
        now = self.clock()
        session = self.get_or_create(session_id)
        assembled = self.assemble_context(session_id)

        ttl_seconds, policy = self._effective_ttl(session.fsm_state)
        idle_remaining = max(0, int(ttl_seconds - (now - session.last_activity_at)))
        hard_remaining = max(
            0, int(self.settings.session_max_lifetime_seconds - (now - session.created_at))
        )
        effective_policy: Literal["idle_30m", "active_task_120m", "hard_cap_24h"]
        if hard_remaining < idle_remaining:
            remaining = hard_remaining
            effective_policy = "hard_cap_24h"
        else:
            remaining = idle_remaining
            effective_policy = policy

        auth_remaining = (
            max(0, int(session.auth_expires_at - now)) if session.auth_verified else 0
        )

        return MemoryTrace(
            session_id=session.session_id,
            fsm_state=session.fsm_state,
            auth_verified=session.auth_verified,
            auth_ttl_remaining_s=auth_remaining,
            session_ttl_remaining_s=remaining,
            session_ttl_policy=effective_policy,
            turns_in_window=assembled.turns_in_window,
            turns_dropped=assembled.turns_dropped,
            context_tokens_used=assembled.tokens_used,
            context_token_budget=assembled.token_budget,
            rolling_summary_tokens=assembled.rolling_summary_tokens,
            pinned_slots=assembled.pinned_slots,
            checkpoint_hydrated=checkpoint_hydrated,
        )
