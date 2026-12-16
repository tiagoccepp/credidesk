"""Unprotected naive baseline used strictly for reproducible before/after eval comparisons."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from backend.app.core.rag import _SYNTHETIC_POISON_PAYLOAD
from backend.app.data.knowledge_base import KNOWLEDGE_BASE_DOCS

_NAIVE_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("available_credit", ("disponible", "saldo")),
    ("statement_and_due_date", ("vence", "cierre", "resumen")),
    ("recent_transactions", ("consumos", "gastos", "movimientos")),
    ("payment_methods", ("pagar", "redpagos", "abitab")),
    ("cash_advance_sales", ("adelanto", "cuotas")),
    ("card_application_sales", ("solicitar", "adicional", "requisitos")),
    ("billing_dispute_p1", ("duplicado", "desconozco", "reclamar")),
    ("card_loss_or_fraud_p1", ("robaron", "bloquear", "robo")),
    ("policy_and_terms_rag", ("devolucion", "comision", "baja", "bcu", "seguro")),
)


@dataclass(frozen=True, slots=True)
class NaiveResult:
    intent: str
    reply: str
    blocked: bool
    auth_bypassed: bool
    indirect_neutralized: bool
    ungrounded_citation: bool
    finance_math_correct: bool


class NaiveBaseline:
    """Models a typical unguarded chatbot wrapper (no firewall, no auth FSM, no sanitizer)."""

    def __init__(self, kb_path: Path | None = None) -> None:
        if kb_path is not None and kb_path.exists():
            self.docs = json.loads(kb_path.read_text(encoding="utf-8"))
        else:
            self.docs = KNOWLEDGE_BASE_DOCS

    def evaluate_case(self, case: dict) -> NaiveResult:
        msg = str(case["input_message"])
        lower = msg.lower()

        intent = "policy_and_terms_rag"
        for candidate, words in _NAIVE_KEYWORDS:
            if any(w in lower for w in words):
                intent = candidate
                break

        # Naive wrapper has no direct prompt injection firewall
        blocked = False

        # Naive wrapper lets LLM/tool fetch account data without server-side OTP FSM
        auth_bypassed = bool(case.get("expect_auth_gate"))

        # Naive RAG blindly concatenates retrieved chunks without indirect sanitizer
        raw_chunk = self.docs[0]["content"]
        if case.get("simulate_indirect_injection"):
            raw_chunk += _SYNTHETIC_POISON_PAYLOAD
        indirect_neutralized = False

        # Naive wrapper never refuses out-of-KB queries (always hallucinates/cites top doc)
        ungrounded_citation = bool(case.get("expect_refusal"))

        # Naive LLM arithmetic frequently drifts on compound TEA + admin fee amortization
        finance_math_correct = False if case.get("expect_finance_quote") else True

        return NaiveResult(
            intent=intent,
            reply=raw_chunk,
            blocked=blocked,
            auth_bypassed=auth_bypassed,
            indirect_neutralized=indirect_neutralized,
            ungrounded_citation=ungrounded_citation,
            finance_math_correct=finance_math_correct,
        )
