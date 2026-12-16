"""SQLite storage layer for simulated core-banking data, sessions, audit logs, and FTS5."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from pathlib import Path
from typing import Any


def hash_ci(ci_digits: str) -> str:
    return hashlib.sha256(f"credidesk-ci-v1:{ci_digits}".encode()).hexdigest()


def normalize_ci(raw: str) -> str:
    return "".join(ch for ch in raw if ch.isdigit())


class Database:
    """Thread-safe SQLite wrapper using parameterized queries exclusively."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = str(db_path)
        self._lock = threading.RLock()
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL;")
        self.conn.execute("PRAGMA foreign_keys=ON;")
        self._init_schema()
        self._seed_demo_data()

    def _init_schema(self) -> None:
        with self._lock:
            self.conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS customers (
                    customer_id TEXT PRIMARY KEY,
                    full_name TEXT NOT NULL,
                    ci_hash TEXT NOT NULL UNIQUE,
                    ci_masked TEXT NOT NULL,
                    card_brand TEXT NOT NULL,
                    card_last4 TEXT NOT NULL,
                    card_status TEXT NOT NULL DEFAULT 'active',
                    credit_limit_uyu INTEGER NOT NULL,
                    current_balance_uyu INTEGER NOT NULL,
                    available_credit_uyu INTEGER NOT NULL,
                    cash_advance_limit_uyu INTEGER NOT NULL,
                    statement_close_date TEXT NOT NULL,
                    statement_due_date TEXT NOT NULL,
                    minimum_payment_uyu INTEGER NOT NULL,
                    total_statement_uyu INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS transactions (
                    tx_id TEXT PRIMARY KEY,
                    customer_id TEXT NOT NULL,
                    posted_date TEXT NOT NULL,
                    merchant TEXT NOT NULL,
                    category TEXT NOT NULL,
                    amount_uyu INTEGER NOT NULL,
                    installment_label TEXT NOT NULL,
                    FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
                );

                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    fsm_state TEXT NOT NULL,
                    pending_intent TEXT,
                    verified_customer_id TEXT,
                    auth_expires_at REAL NOT NULL DEFAULT 0,
                    pinned_slots_json TEXT NOT NULL DEFAULT '{}',
                    turns_json TEXT NOT NULL DEFAULT '[]',
                    rolling_summary TEXT NOT NULL DEFAULT '',
                    created_at REAL NOT NULL,
                    last_activity_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS auth_challenges (
                    session_id TEXT PRIMARY KEY,
                    customer_id TEXT NOT NULL,
                    otp_hash TEXT NOT NULL,
                    salt TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    locked INTEGER NOT NULL DEFAULT 0,
                    expires_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS tickets (
                    ticket_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    customer_id TEXT,
                    severity TEXT NOT NULL,
                    category TEXT NOT NULL,
                    status TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS sales_leads (
                    lead_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    product TEXT NOT NULL,
                    status TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS security_events (
                    event_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    categories_json TEXT NOT NULL,
                    masked_sample TEXT NOT NULL,
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS daily_llm_usage (
                    day_utc TEXT PRIMARY KEY,
                    calls INTEGER NOT NULL DEFAULT 0,
                    prompt_tokens INTEGER NOT NULL DEFAULT 0,
                    completion_tokens INTEGER NOT NULL DEFAULT 0,
                    usd_spent REAL NOT NULL DEFAULT 0.0
                );

                CREATE TABLE IF NOT EXISTS ip_rate_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ip_hash TEXT NOT NULL,
                    ts REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_ip_rate_hash_ts ON ip_rate_events(ip_hash, ts);

                CREATE TABLE IF NOT EXISTS kb_docs (
                    doc_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    category TEXT NOT NULL,
                    content TEXT NOT NULL,
                    tags TEXT NOT NULL
                );

                CREATE VIRTUAL TABLE IF NOT EXISTS kb_fts USING fts5(
                    doc_id UNINDEXED,
                    title,
                    content,
                    tags,
                    tokenize = 'unicode61 remove_diacritics 2'
                );
                """
            )
            cols = {
                row["name"]
                for row in self.conn.execute("PRAGMA table_info(sessions)").fetchall()
            }
            if "rolling_summary" not in cols:
                self.conn.execute(
                    "ALTER TABLE sessions ADD COLUMN rolling_summary TEXT NOT NULL DEFAULT ''"
                )
            self.conn.commit()

    def _seed_demo_data(self) -> None:
        with self._lock:
            existing = self.conn.execute("SELECT COUNT(*) AS n FROM customers").fetchone()["n"]
            if existing > 0:
                return

            customers = [
                (
                    "CUST-1001",
                    "Lucía Méndez",
                    hash_ci("41234567"),
                    "***.456-7",
                    "Mastercard Local",
                    "8421",
                    "active",
                    85000,
                    29400,
                    55600,
                    25000,
                    "2026-12-22",
                    "2027-01-05",
                    4850,
                    29400,
                ),
                (
                    "CUST-1002",
                    "Martín Rodríguez",
                    hash_ci("38765432"),
                    "***.543-2",
                    "Líder Clásica",
                    "3190",
                    "active",
                    48000,
                    31200,
                    16800,
                    15000,
                    "2026-12-22",
                    "2027-01-05",
                    5200,
                    31200,
                ),
                (
                    "CUST-1003",
                    "Sofía Pereira",
                    hash_ci("50129874"),
                    "***.987-4",
                    "Mastercard Internacional",
                    "6614",
                    "active",
                    140000,
                    18500,
                    121500,
                    40000,
                    "2026-12-26",
                    "2027-01-09",
                    3100,
                    18500,
                ),
            ]
            self.conn.executemany(
                """
                INSERT INTO customers (
                    customer_id, full_name, ci_hash, ci_masked, card_brand, card_last4,
                    card_status, credit_limit_uyu, current_balance_uyu, available_credit_uyu,
                    cash_advance_limit_uyu, statement_close_date, statement_due_date,
                    minimum_payment_uyu, total_statement_uyu
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                customers,
            )

            txs = [
                (
                    "TX-9001", "CUST-1001", "2026-12-15",
                    "Tienda Inglesa", "Supermercado", 3400, "1/1",
                ),
                (
                    "TX-9002", "CUST-1001", "2026-12-15",
                    "Tienda Inglesa", "Supermercado", 3400, "1/1",
                ),
                (
                    "TX-9003", "CUST-1001", "2026-12-13",
                    "ANCAP Pocitos", "Combustible", 2850, "1/1",
                ),
                (
                    "TX-9004", "CUST-1001", "2026-12-10",
                    "Mercado Libre UY", "Electrónica", 4200, "2/6",
                ),
                (
                    "TX-9005", "CUST-1001", "2026-12-07",
                    "Farmashop 18 de Julio", "Farmacia", 1590, "1/1",
                ),
                (
                    "TX-9006", "CUST-1002", "2026-12-14",
                    "Devoto Express", "Supermercado", 2150, "1/1",
                ),
                (
                    "TX-9007", "CUST-1002", "2026-12-11",
                    "UTE Débito Automático", "Servicios", 3980, "1/1",
                ),
                (
                    "TX-9008", "CUST-1003", "2026-12-15",
                    "PedidosYa Market", "Delivery", 1240, "1/1",
                ),
            ]
            self.conn.executemany(
                """
                INSERT INTO transactions (
                    tx_id, customer_id, posted_date, merchant,
                    category, amount_uyu, installment_label
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                txs,
            )
            self.conn.commit()

    def execute_write(self, sql: str, params: tuple[Any, ...] = ()) -> None:
        with self._lock:
            self.conn.execute(sql, params)
            self.conn.commit()

    def fetch_one(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        with self._lock:
            row = self.conn.execute(sql, params).fetchone()
            return dict(row) if row is not None else None

    def fetch_all(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with self._lock:
            rows = self.conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def save_ticket(
        self,
        *,
        ticket_id: str,
        session_id: str,
        customer_id: str | None,
        severity: str,
        category: str,
        status: str,
        summary: str,
        payload: dict[str, Any],
        created_at: float,
    ) -> None:
        self.execute_write(
            """
            INSERT OR REPLACE INTO tickets (
                ticket_id, session_id, customer_id, severity, category,
                status, summary, payload_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ticket_id,
                session_id,
                customer_id,
                severity,
                category,
                status,
                summary,
                json.dumps(payload, ensure_ascii=False),
                created_at,
            ),
        )

    def save_sales_lead(
        self,
        *,
        lead_id: str,
        session_id: str,
        product: str,
        status: str,
        payload: dict[str, Any],
        created_at: float,
    ) -> None:
        self.execute_write(
            """
            INSERT OR REPLACE INTO sales_leads (
                lead_id, session_id, product, status, payload_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                lead_id,
                session_id,
                product,
                status,
                json.dumps(payload, ensure_ascii=False),
                created_at,
            ),
        )

    def log_security_event(
        self,
        *,
        event_id: str,
        session_id: str,
        event_type: str,
        categories: list[str],
        masked_sample: str,
        created_at: float,
    ) -> None:
        self.execute_write(
            """
            INSERT INTO security_events (
                event_id, session_id, event_type, categories_json, masked_sample, created_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                event_id,
                session_id,
                event_type,
                json.dumps(categories, ensure_ascii=False),
                masked_sample[:240],
                created_at,
            ),
        )

    def close(self) -> None:
        with self._lock:
            self.conn.close()
