"""Deterministic customer identity challenge, OTP verification, and session-scoped reads."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from backend.app.config import Settings
from backend.app.core.memory import MemoryManager
from backend.app.db import Database, hash_ci, normalize_ci

MAX_OTP_ATTEMPTS = 3
OTP_CHALLENGE_TTL_SECONDS = 300


@dataclass(frozen=True, slots=True)
class ChallengeStartResult:
    ok: bool
    reason: str
    demo_otp: str | None = None
    ci_masked: str | None = None
    card_last4: str | None = None


@dataclass(frozen=True, slots=True)
class OTPVerifyResult:
    verified: bool
    locked: bool
    attempts_remaining: int
    reason: str
    customer_id: str | None = None


def _hash_otp(otp: str, salt: str) -> str:
    return hashlib.sha256(f"{salt}:{otp}".encode()).hexdigest()


class AuthService:
    """Enforces server-side authentication and authorization isolated from LLM control."""

    def __init__(
        self,
        db: Database,
        memory: MemoryManager,
        settings: Settings,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.db = db
        self.memory = memory
        self.settings = settings
        self.clock = clock or time.time

    def start_challenge(
        self, session_id: str, *, ci_raw: str, last4: str
    ) -> ChallengeStartResult:
        ci_digits = normalize_ci(ci_raw)
        clean_last4 = "".join(ch for ch in last4 if ch.isdigit())
        if len(ci_digits) < 7 or len(clean_last4) != 4:
            return ChallengeStartResult(ok=False, reason="invalid_format")

        customer = self.db.fetch_one(
            "SELECT * FROM customers WHERE ci_hash = ? AND card_last4 = ?",
            (hash_ci(ci_digits), clean_last4),
        )
        if customer is None:
            # Generic failure reason avoids leaking which field matched.
            return ChallengeStartResult(ok=False, reason="identity_mismatch")

        otp = f"{secrets.randbelow(1_000_000):06d}"
        salt = secrets.token_hex(16)
        otp_hash = _hash_otp(otp, salt)
        expires_at = self.clock() + OTP_CHALLENGE_TTL_SECONDS

        self.db.execute_write(
            """
            INSERT OR REPLACE INTO auth_challenges (
                session_id, customer_id, otp_hash, salt, attempts, locked, expires_at
            ) VALUES (?, ?, ?, ?, 0, 0, ?)
            """,
            (session_id, customer["customer_id"], otp_hash, salt, expires_at),
        )
        return ChallengeStartResult(
            ok=True,
            reason="challenge_issued",
            demo_otp=otp,
            ci_masked=customer["ci_masked"],
            card_last4=customer["card_last4"],
        )

    def verify_otp(self, session_id: str, otp_raw: str) -> OTPVerifyResult:
        now = self.clock()
        row = self.db.fetch_one(
            "SELECT * FROM auth_challenges WHERE session_id = ?", (session_id,)
        )
        if row is None:
            return OTPVerifyResult(
                verified=False,
                locked=False,
                attempts_remaining=0,
                reason="no_active_challenge",
            )

        if int(row["locked"]) == 1:
            return OTPVerifyResult(
                verified=False,
                locked=True,
                attempts_remaining=0,
                reason="challenge_locked",
            )

        if now >= float(row["expires_at"]):
            self.db.execute_write(
                "DELETE FROM auth_challenges WHERE session_id = ?", (session_id,)
            )
            return OTPVerifyResult(
                verified=False,
                locked=False,
                attempts_remaining=0,
                reason="challenge_expired",
            )

        candidate = "".join(ch for ch in otp_raw if ch.isdigit())
        expected_hash = row["otp_hash"]
        actual_hash = _hash_otp(candidate, row["salt"])

        if not hmac.compare_digest(actual_hash, expected_hash):
            new_attempts = int(row["attempts"]) + 1
            locked = 1 if new_attempts >= MAX_OTP_ATTEMPTS else 0
            self.db.execute_write(
                "UPDATE auth_challenges SET attempts = ?, locked = ? WHERE session_id = ?",
                (new_attempts, locked, session_id),
            )
            return OTPVerifyResult(
                verified=False,
                locked=bool(locked),
                attempts_remaining=max(0, MAX_OTP_ATTEMPTS - new_attempts),
                reason="challenge_locked" if locked else "invalid_otp",
            )

        customer_id = row["customer_id"]
        self.db.execute_write("DELETE FROM auth_challenges WHERE session_id = ?", (session_id,))
        self.memory.update_state(
            session_id,
            fsm_state="AUTHENTICATED",
            verified_customer_id=customer_id,
            auth_expires_at=now + self.settings.auth_ttl_seconds,
        )
        return OTPVerifyResult(
            verified=True,
            locked=False,
            attempts_remaining=MAX_OTP_ATTEMPTS,
            reason="verified",
            customer_id=customer_id,
        )

    def has_active_challenge(self, session_id: str) -> bool:
        row = self.db.fetch_one(
            "SELECT locked, expires_at FROM auth_challenges WHERE session_id = ?", (session_id,)
        )
        if row is None:
            return False
        return int(row["locked"]) == 0 and self.clock() < float(row["expires_at"])

    def require_verified_account(self, session_id: str) -> dict[str, Any]:
        """Derive customer_id exclusively from verified server-side session state."""
        session = self.memory.get_or_create(session_id)
        if not session.auth_verified or not session.verified_customer_id:
            raise PermissionError("session_not_authenticated")

        account = self.db.fetch_one(
            """
            SELECT customer_id, full_name, ci_masked, card_brand, card_last4, card_status,
                   credit_limit_uyu, current_balance_uyu, available_credit_uyu,
                   cash_advance_limit_uyu, statement_close_date, statement_due_date,
                   minimum_payment_uyu, total_statement_uyu
            FROM customers
            WHERE customer_id = ?
            """,
            (session.verified_customer_id,),
        )
        if account is None:
            raise PermissionError("account_not_found")
        return account

    def get_verified_transactions(self, session_id: str, limit: int = 5) -> list[dict[str, Any]]:
        account = self.require_verified_account(session_id)
        return self.db.fetch_all(
            """
            SELECT tx_id, posted_date, merchant, category, amount_uyu, installment_label
            FROM transactions
            WHERE customer_id = ?
            ORDER BY posted_date DESC, tx_id DESC
            LIMIT ?
            """,
            (account["customer_id"], limit),
        )

    def freeze_verified_card(self, session_id: str) -> dict[str, Any]:
        account = self.require_verified_account(session_id)
        self.db.execute_write(
            "UPDATE customers SET card_status = 'frozen' WHERE customer_id = ?",
            (account["customer_id"],),
        )
        return self.require_verified_account(session_id)
