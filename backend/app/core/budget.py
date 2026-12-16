"""Per-IP sliding rate limiter and persistent daily USD/request circuit breaker for LiteLLM."""

from __future__ import annotations

import hashlib
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from backend.app.config import Settings
from backend.app.db import Database


def extract_client_ip(
    remote_addr: str | None,
    x_forwarded_for: str | None,
    settings: Settings,
) -> str:
    """Trust X-Forwarded-For only when explicitly behind a trusted reverse proxy."""
    if settings.effective_trust_proxy and x_forwarded_for:
        first = x_forwarded_for.split(",")[0].strip()
        if first:
            return first
    return (remote_addr or "127.0.0.1").strip()


def _hash_ip(ip: str) -> str:
    return hashlib.sha256(f"credidesk-ip-v1:{ip}".encode()).hexdigest()[:32]


@dataclass(frozen=True, slots=True)
class BudgetDecision:
    allowed_llm: bool
    degraded_reason: str | None
    ip_requests_10m: int
    ip_requests_day: int
    daily_llm_calls: int
    daily_usd_spent: float


class BudgetGuard:
    """Protects LiteLLM quota with IP windows and SQLite-backed daily caps."""

    def __init__(
        self,
        db: Database,
        settings: Settings,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.db = db
        self.settings = settings
        self.clock = clock or time.time

    def _today_utc(self) -> str:
        return datetime.fromtimestamp(self.clock(), tz=UTC).strftime("%Y-%m-%d")

    def _get_daily_usage(self) -> tuple[int, float]:
        day = self._today_utc()
        row = self.db.fetch_one(
            "SELECT calls, usd_spent FROM daily_llm_usage WHERE day_utc = ?", (day,)
        )
        if row is None:
            return 0, 0.0
        return int(row["calls"]), float(row["usd_spent"])

    def snapshot_for_ip(self, client_ip: str) -> tuple[int, int, int, float]:
        now = self.clock()
        ip_h = _hash_ip(client_ip)
        ten_min_ago = now - 600.0
        day_ago = now - 86400.0

        r10 = self.db.fetch_one(
            "SELECT COUNT(*) AS n FROM ip_rate_events WHERE ip_hash = ? AND ts >= ?",
            (ip_h, ten_min_ago),
        )
        rday = self.db.fetch_one(
            "SELECT COUNT(*) AS n FROM ip_rate_events WHERE ip_hash = ? AND ts >= ?",
            (ip_h, day_ago),
        )
        calls, usd = self._get_daily_usage()
        n10 = int(r10["n"]) if r10 is not None else 0
        nday = int(rday["n"]) if rday is not None else 0
        return n10, nday, calls, usd

    def check_and_record_ip(self, client_ip: str, *, record_hit: bool = True) -> BudgetDecision:
        now = self.clock()
        ip_h = _hash_ip(client_ip)
        day_ago = now - 86400.0
        self.db.execute_write("DELETE FROM ip_rate_events WHERE ts < ?", (day_ago,))

        req_10m, req_day, daily_calls, daily_usd = self.snapshot_for_ip(client_ip)
        if record_hit:
            self.db.execute_write(
                "INSERT INTO ip_rate_events (ip_hash, ts) VALUES (?, ?)", (ip_h, now)
            )
            req_10m += 1
            req_day += 1

        if not self.settings.litellm_enabled:
            return BudgetDecision(
                allowed_llm=False,
                degraded_reason="litellm_not_configured",
                ip_requests_10m=req_10m,
                ip_requests_day=req_day,
                daily_llm_calls=daily_calls,
                daily_usd_spent=daily_usd,
            )

        if daily_usd >= self.settings.daily_max_usd:
            return BudgetDecision(
                allowed_llm=False,
                degraded_reason="daily_usd_budget_exceeded",
                ip_requests_10m=req_10m,
                ip_requests_day=req_day,
                daily_llm_calls=daily_calls,
                daily_usd_spent=daily_usd,
            )

        if daily_calls >= self.settings.daily_max_llm_calls:
            return BudgetDecision(
                allowed_llm=False,
                degraded_reason="daily_call_cap_exceeded",
                ip_requests_10m=req_10m,
                ip_requests_day=req_day,
                daily_llm_calls=daily_calls,
                daily_usd_spent=daily_usd,
            )

        if req_10m > self.settings.ip_max_req_per_10m:
            return BudgetDecision(
                allowed_llm=False,
                degraded_reason="ip_rate_limit_10m",
                ip_requests_10m=req_10m,
                ip_requests_day=req_day,
                daily_llm_calls=daily_calls,
                daily_usd_spent=daily_usd,
            )

        if req_day > self.settings.ip_max_req_per_day:
            return BudgetDecision(
                allowed_llm=False,
                degraded_reason="ip_rate_limit_24h",
                ip_requests_10m=req_10m,
                ip_requests_day=req_day,
                daily_llm_calls=daily_calls,
                daily_usd_spent=daily_usd,
            )

        return BudgetDecision(
            allowed_llm=True,
            degraded_reason=None,
            ip_requests_10m=req_10m,
            ip_requests_day=req_day,
            daily_llm_calls=daily_calls,
            daily_usd_spent=daily_usd,
        )

    def record_llm_usage(
        self, *, prompt_tokens: int, completion_tokens: int, cost_usd: float
    ) -> tuple[int, float]:
        day = self._today_utc()
        self.db.execute_write(
            """
            INSERT INTO daily_llm_usage (
                day_utc, calls, prompt_tokens, completion_tokens, usd_spent
            )
            VALUES (?, 1, ?, ?, ?)
            ON CONFLICT(day_utc) DO UPDATE SET
                calls = calls + 1,
                prompt_tokens = prompt_tokens + excluded.prompt_tokens,
                completion_tokens = completion_tokens + excluded.completion_tokens,
                usd_spent = usd_spent + excluded.usd_spent
            """,
            (day, prompt_tokens, completion_tokens, cost_usd),
        )
        return self._get_daily_usage()
