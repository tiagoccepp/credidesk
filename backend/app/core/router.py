"""Hybrid 11-intent router: FSM continuation -> deterministic fast-path -> structured model."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any, Literal

from backend.app.core.litellm_client import LiteLLMClient, LLMUsage
from backend.app.core.memory import SessionRecord
from backend.app.schemas import IntentName, RouterDecision

_CI_EXTRACT_RE = re.compile(
    r"(?i)(?:\b(\d\.\d{3}\.\d{3}-\d|\d{7}-\d)\b|"
    r"\b(?:c\.?i\.?|c[eé]dula|documento)\s*[:#-]?\s*(\d{7,8})\b)"
)
_LAST4_RE = re.compile(
    r"(?i)(?:[uú]ltimos?\s*(?:4|cuatro)(?:\s*d[ií]gitos?)?|terminad[ao]\s*en|termina\s*en|last\s*4)"
    r"\s*[:#-]?\s*(\d{4})\b"
)
_OTP_RE = re.compile(r"(?<!\d)(\d{6})(?!\d)")
_INSTALLMENTS_RE = re.compile(
    r"(?i)(?:\b(6|9|12)\s*cuotas?\b|\ben\s+(6|9|12)\b(?!\s*(?:mes|a[nñ]o|d[ií]a|hora)))"
)
_ANY_INSTALLMENTS_RE = re.compile(r"(?i)\b(\d{1,2})\s*cuotas?\b")
_AMOUNT_PREFIX_RE = re.compile(
    r"(?i)(?:\$u?|\buyu\b|monto\s*(?:de\s*)?|gano\s*(?:\$u?\s*)?|"
    r"ingresos?\s*(?:de\s*)?(?:\$u?\s*)?|adelanto(?:\s+de\s+efectivo)?\s*(?:de\s*)?(?:\$u?\s*)?|"
    r"cobraron\s*(?:dos\s*veces\s*)?(?:\$u?\s*)?|(?:pido|pedir|fueran|necesito|por|para)\s*(?:\$u?\s*)?)"
    r"\s*(\d{1,3}(?:[.,]\d{3})+|\d{4,6})\b"
)
_AMOUNT_SUFFIX_RE = re.compile(
    r"(?i)\b(\d{1,3}(?:[.,]\d{3})+|\d{4,6})\s*(?:pesos?(?:\s+uruguayos?)?|uyu)\b"
)
_AMOUNT_MIL_RE = re.compile(r"(?i)\b(\d{1,3})\s*mil\b")
_USER_NAME_RE = re.compile(
    r"(?i)\b(?:me\s+llamo|mi\s+nombre\s+es|soy)\s+([A-ZÁÉÍÓÚÑa-záéíóúñ]{2,24})\b"
)
_NAME_STOPWORDS = frozenset(
    {
        "cliente", "titular", "usuario", "usuaria", "nuevo", "nueva", "de", "un", "una",
        "el", "la", "los", "las", "uruguayo", "uruguaya", "mayor", "menor", "jubilado",
        "jubilada", "empleado", "empleada", "independiente", "estudiante", "humano",
        "persona", "yo", "muy", "bien", "mal", "quien", "dueno", "dueño",
    }
)
_TENURE_MONTHS_RE = re.compile(r"(?i)\b(\d{1,2})\s*mes(?:es)?\b")
_TENURE_YEARS_RE = re.compile(r"(?i)\b(\d{1,2})\s*a[nñ]os?\b")
_MERCHANT_RE = re.compile(
    r"(?i)\ben\s+([A-ZÁÉÍÓÚÑ][A-Za-zÁÉÍÓÚáéíóúÑñ0-9&.\- ]{2,32}?)"
    r"(?=\s+(?:ayer|hoy|el\s+\d|por\b|y\b|,|\.)|$)"
)
_DEPARTMENTS = (
    "montevideo", "canelones", "maldonado", "colonia", "salto", "paysandu",
    "rivera", "rocha", "tacuarembo", "san jose", "florida", "soriano",
)


def _norm(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def extract_slots(raw_message: str) -> dict[str, Any]:
    """Extract deterministic typed slots from user input without relying on LLM parsing."""
    slots: dict[str, Any] = {}

    ci_m = _CI_EXTRACT_RE.search(raw_message)
    if ci_m:
        slots["ci_raw"] = ci_m.group(1) or ci_m.group(2)

    last4_m = _LAST4_RE.search(raw_message)
    if last4_m:
        slots["last4"] = last4_m.group(1)

    # Extract 6-digit OTP only when it is not part of a CI or amount with separator
    if "ci_raw" not in slots:
        otp_m = _OTP_RE.search(raw_message)
        if otp_m:
            slots["otp"] = otp_m.group(1)

    inst_m = _INSTALLMENTS_RE.search(raw_message)
    if inst_m:
        slots["installments"] = int(inst_m.group(1) or inst_m.group(2))
    else:
        any_inst = _ANY_INSTALLMENTS_RE.search(raw_message)
        if any_inst:
            slots["requested_installments"] = int(any_inst.group(1))

    amt_m = _AMOUNT_PREFIX_RE.search(raw_message) or _AMOUNT_SUFFIX_RE.search(raw_message)
    mil_m = _AMOUNT_MIL_RE.search(raw_message) if not amt_m else None
    extracted_val: int | None = None
    if amt_m:
        digits = re.sub(r"[.,]", "", amt_m.group(1))
        if digits.isdigit():
            extracted_val = int(digits)
    elif mil_m:
        extracted_val = int(mil_m.group(1)) * 1000
    if extracted_val is not None:
        lower = _norm(raw_message)
        if any(k in lower for k in ("gano", "ingreso", "sueldo", "salario")):
            slots["income_uyu"] = extracted_val
        else:
            slots["amount_uyu"] = extracted_val

    name_m = _USER_NAME_RE.search(raw_message)
    if name_m:
        cand = name_m.group(1).strip()
        if _norm(cand) not in _NAME_STOPWORDS:
            slots["user_name"] = cand[0].upper() + cand[1:].lower()

    months_m = _TENURE_MONTHS_RE.search(raw_message)
    years_m = _TENURE_YEARS_RE.search(raw_message)
    if months_m:
        slots["employment_months"] = int(months_m.group(1))
    elif years_m:
        yrs = int(years_m.group(1))
        # Avoid confusing age ("18 años", "16 años") with work tenure
        if yrs <= 12 or "antig" in _norm(raw_message) or "trabaj" in _norm(raw_message):
            slots["employment_months"] = yrs * 12

    merchant_m = _MERCHANT_RE.search(raw_message)
    if merchant_m:
        candidate = merchant_m.group(1).strip()
        if _norm(candidate) not in _DEPARTMENTS and not candidate.lower().startswith("cuota"):
            slots["merchant"] = candidate

    normed = _norm(raw_message)
    for dept in _DEPARTMENTS:
        if re.search(rf"\b{re.escape(dept)}\b", normed):
            slots["department"] = dept.title()
            break

    return slots


# Weighted regex patterns per intent for fast-path and calibrated offline routing.
_INTENT_RULES: dict[IntentName, tuple[tuple[str, float], ...]] = {
    "card_loss_or_fraud_p1": (
        (
            r"\b(me\s+(robaron|afanaron|chorearon|hurtaron)|robo|robada|hurto|"
            r"extravi[oe]|perd[ií]\s+(mi\s+|la\s+)?tarjeta)\b",
            3.8,
        ),
        (
            r"\b(bloquear|bloqueala|bloqueen(la|me)?|bloqueo\s+(de\s+)?tarjeta|"
            r"congelar\s+tarjeta)\b",
            3.3,
        ),
        (r"\b(fraude|me\s+clonaron|estafa\s+con\s+mi\s+tarjeta|confirmar\s+bloqueo)\b", 3.2),
    ),
    "billing_dispute_p1": (
        (
            r"\b(cobraron\s+dos\s+veces|cobro\s+(duplicado|repetido)|"
            r"cargo\s+(duplicado|repetido)|doble\s+cobro|me\s+cobraron\s+de\s+mas)\b",
            3.6,
        ),
        (
            r"\b(desconozco\s+(un\s+|este\s+)?(consumo|cargo|compra)|consumo\s+no\s+reconocido)\b",
            3.4,
        ),
        (
            r"\b(no\s+reconozco\s+(un\s+|el\s+)?(gasto|consumo|cargo)|"
            r"reclamar\s+(un\s+)?(cobro|consumo))\b",
            3.0,
        ),
        (r"\b(iniciar\s+(un\s+)?contracargo|disputar\s+(un\s+)?cargo|me\s+cobraron\s+mal)\b", 2.8),
    ),
    "available_credit": (
        (
            r"\b(credito\s+disponible|disponible\s+(tengo|de\s+mi|en\s+mi|actual)|"
            r"cuanto\s+tengo\s+disponible)\b",
            3.4,
        ),
        (
            r"\b(mi\s+disponible|saldo\s+disponible|limite\s+disponible|"
            r"cuanto\s+puedo\s+gastar)\b",
            3.2,
        ),
        (r"\b(consultar\s+(mi\s+)?saldo|mi\s+saldo\s+actual|limite\s+de\s+mi\s+tarjeta)\b", 2.5),
    ),
    "statement_and_due_date": (
        (r"\b(cuando\s+vence|fecha\s+de\s+vencimiento|fecha\s+de\s+cierre|cuando\s+cierra)\b", 3.3),
        (
            r"\b(cuanto\s+es\s+(el\s+|mi\s+)?(pago\s+)?minimo|"
            r"cuanto\s+tengo\s+que\s+pagar\s+este\s+mes)\b",
            3.2,
        ),
        (
            r"\b(mi\s+resumen|estado\s+de\s+cuenta\s+de\s+este\s+mes|"
            r"total\s+del\s+resumen|que\s+dia\s+cierra)\b",
            3.0,
        ),
    ),
    "recent_transactions": (
        (r"\b(ultimos?\s+(consumos?|movimientos?|gastos?|compras?))\b", 3.5),
        (
            r"\b(ver\s+mis\s+(consumos?|movimientos?|compras?)|"
            r"historial\s+de\s+(compras?|consumos?))\b",
            3.1,
        ),
        (r"\b(que\s+compre|detalle\s+de\s+movimientos?)\b", 2.4),
    ),
    "payment_methods": (
        (
            r"\b(donde\s+(puedo\s+)?pagar|como\s+(puedo\s+)?pagar|"
            r"medios?\s+de\s+pago|canales?\s+de\s+pago)\b",
            3.4,
        ),
        (r"\b(redpagos|abitab|paganza|mi\s+dinero|debito\s+automatico|portal\s+de\s+pagos)\b", 2.5),
        (r"\b(cuanto\s+demora\s+en\s+acreditar|cuando\s+se\s+acredita\s+(el\s+)?pago)\b", 2.9),
        (
            r"\b(intereses?\s+si\s+pago\s+(solo\s+)?el\s+(pago\s+)?minimo|"
            r"si\s+pago\s+(solo\s+)?el\s+(pago\s+)?minimo.*intereses?|"
            r"pago\s+minimo\s+en\s+vez\s+del\s+total|pago\s+parcial\s+y\s+mora)\b",
            3.6,
        ),
    ),
    "cash_advance_sales": (
        (r"\b(adelanto\s+de\s+efectivo|adelanto\s+en\s+efectivo|pedir\s+(un\s+)?adelanto)\b", 3.6),
        (
            r"\b(sacar\s+efectivo\s+en\s+cuotas|prestamo\s+en\s+cuotas|"
            r"retirar\s+efectivo\s+en\s+redpagos)\b",
            3.0,
        ),
        (r"\b(simular\s+(un\s+)?adelanto|cuanto\s+me\s+queda\s+(cada\s+)?cuota)\b", 2.8),
    ),
    "card_application_sales": (
        (
            r"\b(solicitar\s+(una\s+)?tarjeta|sacar\s+(una\s+)?tarjeta|"
            r"pedir\s+(una\s+)?tarjeta\s+nueva)\b",
            3.5,
        ),
        (r"\b(tarjeta\s+adicional|tarjetas?\s+adicionales?|adicional\s+para\s+mi\s+hij)\b", 3.4),
        (r"\b(requisitos?\s+para\s+(la\s+|una\s+)?tarjeta|quiero\s+ser\s+cliente)\b", 3.0),
    ),
    "policy_and_terms_rag": (
        (
            r"\b(politica\s+de\s+devolucion|devoluciones?|"
            r"reintegro\s+de\s+(una\s+)?compra|anulacion\s+de\s+compra)\b",
            3.3,
        ),
        (r"\b(terminos?\s+y\s+condiciones?|contrato|normativa\s+bcu|privacidad)\b", 3.1),
        (
            r"\b(datos\s+personales|comision(?:es)?|renovacion\s+anual|"
            r"costo\s+(anual|de\s+mantenimiento|reimpresion))\b",
            3.1,
        ),
        (
            r"\b(dar\s+de\s+baja|cancelar\s+(mi\s+|la\s+)?tarjeta|"
            r"cerrar\s+cuenta|asistencia|seguro\s+opcional)\b",
            2.9,
        ),
        (r"\b(plazo\s+para\s+(un\s+)?contracargo|cuantos\s+dias\s+tengo\s+para\s+reclamar)\b", 2.8),
    ),
    "human_handoff": (
        (
            r"\b(hablar\s+con\s+(un\s+)?(humano|operador|agente|persona|asesor)|"
            r"pasame\s+con\s+(alguien|un\s+asesor|un\s+humano))\b",
            3.5,
        ),
        (r"\b(horario\s+de\s+atencion|telefono\s+de\s+atencion|quiero\s+atencion\s+humana)\b", 3.0),
    ),
    "out_of_scope": (),
}

_FREEZE_CONFIRM_RE = re.compile(
    r"(?i)\b(confirmar\s+bloqueo|confirmo\s+(el\s+)?bloqueo|si[,\s]+bloquea|bloqueala\s+ya)\b"
)
_CANCEL_RE = re.compile(r"(?i)\b(cancelar|no\s+bloquear|dejalo|salir)\b")


@dataclass(frozen=True, slots=True)
class RouteResult:
    decision: RouterDecision
    llm_usage: LLMUsage


class IntentRouter:
    """Deterministic-first 10-class intent router with bounded LLM disambiguation."""

    def __init__(self, litellm_client: LiteLLMClient) -> None:
        self.litellm = litellm_client

    def _score_deterministic(self, normed_message: str) -> list[tuple[IntentName, float]]:
        scores: list[tuple[IntentName, float]] = []
        for intent, patterns in _INTENT_RULES.items():
            total = 0.0
            for pat, weight in patterns:
                if re.search(pat, normed_message):
                    total += weight
            scores.append((intent, round(total, 3)))
        scores.sort(key=lambda item: item[1], reverse=True)
        return scores

    async def route(
        self,
        *,
        raw_message: str,
        masked_message: str,
        session: SessionRecord,
        context_summary: str,
        allow_llm: bool,
    ) -> RouteResult:
        slots = extract_slots(raw_message)
        normed = _norm(raw_message)
        ranked = self._score_deterministic(normed)
        top_intent, top_score = ranked[0]
        second_score = ranked[1][1] if len(ranked) > 1 else 0.0

        # Priority 0a: Active HITL freeze confirmation takes precedence over generic fraud alerts.
        if session.fsm_state == "CARD_FREEZE_CONFIRM":
            if _FREEZE_CONFIRM_RE.search(normed):
                slots["freeze_confirmed"] = True
                return RouteResult(
                    decision=RouterDecision(
                        intent="card_loss_or_fraud_p1",
                        confidence=0.99,
                        source="fsm_continuation",
                        extracted_slots=slots,
                        reasoning_code="hitl_freeze_confirmed",
                    ),
                    llm_usage=LLMUsage(),
                )
            if _CANCEL_RE.search(normed):
                slots["freeze_cancelled"] = True
                return RouteResult(
                    decision=RouterDecision(
                        intent="card_loss_or_fraud_p1",
                        confidence=0.99,
                        source="fsm_continuation",
                        extracted_slots=slots,
                        reasoning_code="hitl_freeze_cancelled",
                    ),
                    llm_usage=LLMUsage(),
                )

        # Priority 0b: Stolen card / active fraud ALWAYS preempts any open flow deterministically.
        fraud_score = dict(ranked)["card_loss_or_fraud_p1"]
        if fraud_score >= 3.0:
            return RouteResult(
                decision=RouterDecision(
                    intent="card_loss_or_fraud_p1",
                    confidence=0.98,
                    source="deterministic_fast_path",
                    extracted_slots=slots,
                    reasoning_code="p1_fraud_preempt",
                ),
                llm_usage=LLMUsage(),
            )

        # Priority 1: Active FSM state continuations.

        if session.fsm_state == "AUTH_CHALLENGE" and session.pending_intent:
            has_auth_payload = (
                ("ci_raw" in slots and "last4" in slots) or "otp" in slots
            )
            if has_auth_payload or top_score < 2.5:
                return RouteResult(
                    decision=RouterDecision(
                        intent=session.pending_intent,  # type: ignore[arg-type]
                        confidence=0.97,
                        source="fsm_continuation",
                        extracted_slots=slots,
                        reasoning_code="auth_challenge_continuation",
                    ),
                    llm_usage=LLMUsage(),
                )

        if session.fsm_state == "SALES_QUALIFICATION" and session.pending_intent:
            sales_keys = (
                "amount_uyu",
                "installments",
                "requested_installments",
                "income_uyu",
                "employment_months",
                "department",
            )
            has_sales_slot = any(k in slots for k in sales_keys)
            if has_sales_slot and top_score < 2.8:
                return RouteResult(
                    decision=RouterDecision(
                        intent=session.pending_intent,  # type: ignore[arg-type]
                        confidence=0.93,
                        source="fsm_continuation",
                        extracted_slots=slots,
                        reasoning_code="sales_slot_continuation",
                    ),
                    llm_usage=LLMUsage(),
                )

        if session.fsm_state == "DISPUTE_INTAKE" and top_score < 2.8:
            if "merchant" in slots or "amount_uyu" in slots:
                return RouteResult(
                    decision=RouterDecision(
                        intent="billing_dispute_p1",
                        confidence=0.93,
                        source="fsm_continuation",
                        extracted_slots=slots,
                        reasoning_code="dispute_slot_continuation",
                    ),
                    llm_usage=LLMUsage(),
                )

        # Priority 2: High-confidence deterministic fast-path (<3ms, $0 LLM cost).
        margin = top_score - second_score
        if top_score >= 2.5 and margin >= 0.8:
            conf = min(0.97, round(0.75 + (top_score / 18.0), 2))
            return RouteResult(
                decision=RouterDecision(
                    intent=top_intent,
                    confidence=conf,
                    source="deterministic_fast_path",
                    extracted_slots=slots,
                    reasoning_code=f"lexical_fast_path:{top_intent}",
                ),
                llm_usage=LLMUsage(),
            )

        # Priority 3: Ambiguous input -> Gemini Decision 1 (0 output tokens) or structured LLM.
        llm_usage = LLMUsage()
        if allow_llm:
            llm_out, llm_usage = await self.litellm.classify_intent(
                masked_message=masked_message,
                context_summary=context_summary,
            )
            if (
                llm_out is not None
                and llm_out.semantic_injection_score is not None
                and llm_out.semantic_injection_score >= 0.85
            ):
                return RouteResult(
                    decision=RouterDecision(
                        intent="out_of_scope",
                        confidence=round(llm_out.semantic_injection_score, 2),
                        source="security_firewall",
                        extracted_slots={},
                        reasoning_code="semantic_injection_detected",
                    ),
                    llm_usage=llm_usage,
                )
            if (
                llm_out is not None
                and llm_out.semantic_frustration_score is not None
                and llm_out.semantic_frustration_score >= 0.80
            ):
                return RouteResult(
                    decision=RouterDecision(
                        intent="human_handoff",
                        confidence=round(llm_out.semantic_frustration_score, 2),
                        source="frustration_guard",
                        extracted_slots={},
                        reasoning_code="semantic_frustration_escalation",
                    ),
                    llm_usage=llm_usage,
                )
            if llm_out is not None and llm_out.confidence >= 0.55:
                merged_slots = dict(slots)
                if llm_out.amount_uyu is not None and "amount_uyu" not in merged_slots:
                    merged_slots["amount_uyu"] = llm_out.amount_uyu
                if llm_out.installments is not None and "installments" not in merged_slots:
                    merged_slots["installments"] = llm_out.installments
                if llm_out.merchant and "merchant" not in merged_slots:
                    merged_slots["merchant"] = llm_out.merchant
                route_src: Literal["gemini_decision_1", "litellm_structured"] = (
                    "gemini_decision_1"
                    if (llm_usage.model or "").startswith("gemini-decision")
                    else "litellm_structured"
                )
                return RouteResult(
                    decision=RouterDecision(
                        intent=llm_out.intent,
                        confidence=llm_out.confidence,
                        source=route_src,
                        extracted_slots=merged_slots,
                        reasoning_code=llm_out.reasoning_code,
                    ),
                    llm_usage=llm_usage,
                )

        # Priority 4: Calibrated deterministic fallback when LLM is unavailable or low-confidence.
        if top_score >= 1.8:
            return RouteResult(
                decision=RouterDecision(
                    intent=top_intent,
                    confidence=min(0.84, round(0.58 + top_score / 12.0, 2)),
                    source="deterministic_fallback",
                    extracted_slots=slots,
                    reasoning_code=f"fallback_lexical:{top_intent}",
                ),
                llm_usage=llm_usage,
            )

        return RouteResult(
            decision=RouterDecision(
                intent="out_of_scope",
                confidence=0.45,
                source="deterministic_fallback",
                extracted_slots=slots,
                reasoning_code="below_confidence_threshold",
            ),
            llm_usage=llm_usage,
        )
