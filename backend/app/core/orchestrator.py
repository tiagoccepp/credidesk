"""9-stage zero-trust conversation orchestrator and deterministic finite state machine."""

from __future__ import annotations

import re
import secrets
import time
import unicodedata
from collections.abc import Callable
from typing import Any

from backend.app.config import Settings
from backend.app.core.budget import BudgetGuard
from backend.app.core.finance import calculate_cash_advance
from backend.app.core.litellm_client import LiteLLMClient, LLMUsage
from backend.app.core.memory import MemoryManager, SessionRecord
from backend.app.core.rag import HybridRAG
from backend.app.core.router import IntentRouter, extract_slots
from backend.app.core.verifier import verify_grounded_output
from backend.app.db import Database
from backend.app.schemas import (
    ChatRequest,
    ChatResponse,
    ExecutionPath,
    IntentName,
    QuotaTrace,
    RetrievedChunk,
    RouterDecision,
    SecurityTrace,
    StageTrace,
)
from backend.app.security.auth import AuthService
from backend.app.security.firewall import scan_direct_injection
from backend.app.security.frustration import detect_frustration
from backend.app.security.pii import contains_sensitive_pii, mask_pii

_AUTH_REQUIRED_INTENTS: frozenset[str] = frozenset(
    {"available_credit", "statement_and_due_date", "recent_transactions"}
)
_MEMORY_RECALL_RE = re.compile(
    r"(?i)\b(de\s+que\s+estabamos\s+hablando|de\s+que\s+hablabamos|que\s+te\s+pregunte|"
    r"te\s+acordas|recordas|como\s+me\s+llamo|cual\s+es\s+mi\s+nombre|"
    r"resumime|resumen\s+de\s+(la|nuestra)\s+conversacion|que\s+hablamos|"
    r"que\s+vimos|cual\s+fue\s+(el\s+monto|mi\s+ultima)|cuanto\s+te\s+pedi|"
    r"tenes\s+memoria|tenes\s+contexto)\b"
)
_GREETING_ONLY_RE = re.compile(
    r"(?i)^\s*(hola|buenas(?:\s+(tardes|noches|dias))?|buen\s+dia|que\s+tal|hey)"
    r"(?:\s*[!,.]*\s*(?:como\s+estas|todo\s+bien|me\s+llamo\s+[a-záéíóúñ]+|"
    r"soy\s+[a-záéíóúñ]+|mi\s+nombre\s+es\s+[a-záéíóúñ]+))?\s*[!?.]*\s*$"
)
_OUT_OF_KB_TOPIC_TERMS = (
    "millas", "aereas", "cripto", "bitcoin", "puntos", "hipotecario",
    "plazo fijo", "caja de ahorro", "auto", "receta", "clima",
)


def _norm_txt(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def _preserved_profile_slots(slots: dict[str, Any]) -> dict[str, Any]:
    return {"user_name": slots["user_name"]} if "user_name" in slots else {}


def _fmt_uyu(amount: int) -> str:
    return f"$U {amount:,}".replace(",", ".")


class ChatOrchestrator:
    """Enforces zero-trust boundaries around all 10 consumer-credit workflows."""

    def __init__(
        self,
        *,
        db: Database,
        settings: Settings,
        clock: Callable[[], float] | None = None,
        litellm_client: LiteLLMClient | None = None,
    ) -> None:
        self.db = db
        self.settings = settings
        self.clock = clock or time.time
        self.memory = MemoryManager(db=db, settings=settings, clock=self.clock)
        self.auth = AuthService(db=db, memory=self.memory, settings=settings, clock=self.clock)
        self.budget = BudgetGuard(db=db, settings=settings, clock=self.clock)
        self.rag = HybridRAG(db=db)
        self.litellm = litellm_client or LiteLLMClient(settings=settings)
        self.router = IntentRouter(litellm_client=self.litellm)

    async def handle(
        self,
        req: ChatRequest,
        *,
        client_ip: str = "127.0.0.1",
        record_ip_quota: bool = True,
    ) -> ChatResponse:
        started = time.perf_counter()
        stages: list[StageTrace] = []

        # Stage 1: PII Masking boundary
        t0 = time.perf_counter()
        pii_res = mask_pii(req.message)
        stages.append(
            StageTrace(
                stage="pii_masking",
                status="ok",
                duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                detail=(
                    f"Redacted: {', '.join(pii_res.detected_types)}"
                    if pii_res.detected_types
                    else "No raw PII detected"
                ),
            )
        )

        # Stage 2: Budget & Rate Guard
        t0 = time.perf_counter()
        budget_dec = self.budget.check_and_record_ip(client_ip, record_hit=record_ip_quota)
        stages.append(
            StageTrace(
                stage="quota_guard",
                status="ok" if budget_dec.allowed_llm else "fallback",
                duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                detail=(
                    "LiteLLM live budget available"
                    if budget_dec.allowed_llm
                    else f"Deterministic fallback ({budget_dec.degraded_reason})"
                ),
            )
        )

        # Stage 3: Direct Prompt Injection Firewall
        t0 = time.perf_counter()
        fw = scan_direct_injection(req.message)
        if fw.blocked:
            event_id = f"SEC-{secrets.token_hex(4).upper()}"
            self.db.log_security_event(
                event_id=event_id,
                session_id=req.session_id,
                event_type="direct_prompt_injection",
                categories=fw.categories,
                masked_sample=pii_res.masked_text,
                created_at=self.clock(),
            )
            stages.append(
                StageTrace(
                    stage="direct_firewall",
                    status="blocked",
                    duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                    detail=f"Blocked: {', '.join(fw.categories)}",
                )
            )
            self.memory.get_or_create(req.session_id)
            reply = (
                "No puedo procesar esa solicitud porque incumple las políticas de seguridad del "
                "sistema. Puedo ayudarte con consultas sobre tu tarjeta, medios de pago, "
                "adelantos, políticas vigentes o reclamos."
            )
            return ChatResponse(
                session_id=req.session_id,
                reply=reply,
                citations=[],
                router=RouterDecision(
                    intent="out_of_scope",
                    confidence=1.0,
                    source="security_firewall",
                    extracted_slots={},
                    reasoning_code="direct_injection_blocked",
                ),
                execution_path="security_blocked",
                structured_artifact={
                    "type": "security_event",
                    "event_id": event_id,
                    "blocked": True,
                    "categories": fw.categories,
                },
                retrieved_chunks=[],
                security=SecurityTrace(
                    pii_detected=pii_res.detected_types,
                    masked_input=pii_res.masked_text,
                    direct_injection_blocked=True,
                    direct_injection_categories=fw.categories,
                    indirect_injection_neutralized=False,
                    citation_check_passed=True,
                    output_pii_leak_detected=False,
                ),
                memory=self.memory.build_trace(req.session_id),
                quota=self._build_quota_trace(budget_dec, LLMUsage()),
                stages=stages,
                total_latency_ms=round((time.perf_counter() - started) * 1000, 2),
                session_checkpoint=self.memory.export_checkpoint(req.session_id),
            )

        stages.append(
            StageTrace(
                stage="direct_firewall",
                status="ok",
                duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                detail="Clean input",
            )
        )

        # Stage 4: Dual-TTL Memory, Serverless Checkpoint Hydration & Context Window Assembly
        t0 = time.perf_counter()
        checkpoint_hydrated = self.memory.hydrate_from_checkpoint(
            req.session_id, req.session_checkpoint
        )
        session = self.memory.get_or_create(req.session_id)
        early_slots = extract_slots(req.message)
        if (
            "user_name" in early_slots
            and session.pinned_slots.get("user_name") != early_slots["user_name"]
        ):
            updated_name_slots = dict(session.pinned_slots)
            updated_name_slots["user_name"] = early_slots["user_name"]
            session = self.memory.update_state(req.session_id, pinned_slots=updated_name_slots)

        assembled = self.memory.assemble_context(req.session_id)
        mem_detail = (
            f"State={session.fsm_state} · "
            f"{assembled.tokens_used}/{assembled.token_budget} tok"
        )
        if checkpoint_hydrated:
            mem_detail += " · hydrated from signed checkpoint"
        stages.append(
            StageTrace(
                stage="memory_context",
                status="ok",
                duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                detail=mem_detail,
            )
        )

        # Stage 4b: Deterministic Anger / Frustration Detector + Strike Accumulator
        t0 = time.perf_counter()
        frust = detect_frustration(req.message)
        prior_strikes = int(session.pinned_slots.get("frustration_strikes", 0))
        if frust.level == "high":
            frust_strikes = prior_strikes + 2
        elif frust.level == "moderate":
            frust_strikes = prior_strikes + 1
        else:
            frust_strikes = 0

        if frust_strikes != prior_strikes:
            updated_slots = dict(session.pinned_slots)
            if frust_strikes > 0:
                updated_slots["frustration_strikes"] = frust_strikes
            else:
                updated_slots.pop("frustration_strikes", None)
            session = self.memory.update_state(req.session_id, pinned_slots=updated_slots)

        frust_level = frust.level
        frust_signals = list(frust.signals)
        stages.append(
            StageTrace(
                stage="frustration_detector",
                status="blocked" if (frust.escalate_immediately or frust_strikes >= 2) else "ok",
                duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                detail=(
                    f"level={frust_level}, strikes={frust_strikes}"
                    + (f" ({', '.join(frust_signals)})" if frust_signals else "")
                ),
            )
        )

        # Stage 5: Hybrid 11-Intent Router (or direct conversational memory recall)
        t0 = time.perf_counter()
        norm_msg = _norm_txt(req.message)
        is_memory_recall = bool(_MEMORY_RECALL_RE.search(norm_msg))
        is_pure_greeting = bool(_GREETING_ONLY_RE.match(norm_msg))

        if is_memory_recall and not frust.escalate_immediately and frust_strikes < 2:
            total_usage = LLMUsage()
            decision = RouterDecision(
                intent="out_of_scope",
                confidence=0.96,
                source="fsm_continuation",
                extracted_slots=early_slots,
                reasoning_code="conversation_memory_recall",
            )
        elif is_pure_greeting and not frust.escalate_immediately and frust_strikes < 2:
            total_usage = LLMUsage()
            decision = RouterDecision(
                intent="out_of_scope",
                confidence=0.95,
                source="deterministic_fast_path",
                extracted_slots=early_slots,
                reasoning_code="greeting_with_context",
            )
        else:
            route_res = await self.router.route(
                raw_message=req.message,
                masked_message=pii_res.masked_text,
                session=session,
                context_summary=assembled.rendered_summary,
                allow_llm=budget_dec.allowed_llm,
            )
            total_usage = route_res.llm_usage
            if total_usage.called and total_usage.cost_usd > 0:
                self.budget.record_llm_usage(
                    prompt_tokens=total_usage.prompt_tokens,
                    completion_tokens=total_usage.completion_tokens,
                    cost_usd=total_usage.cost_usd,
                )
            decision = route_res.decision

        # Escalate severe/repeated frustration to human unless P1 stolen card preempts.
        if decision.intent != "card_loss_or_fraud_p1":
            if decision.reasoning_code == "semantic_frustration_escalation":
                frust_level = "high"
                if "semantic_frustration" not in frust_signals:
                    frust_signals.append("semantic_frustration")
            elif frust.escalate_immediately or frust_strikes >= 2:
                frust_level = "high"
                decision = RouterDecision(
                    intent="human_handoff",
                    confidence=0.96,
                    source="frustration_guard",
                    extracted_slots=decision.extracted_slots,
                    reasoning_code="customer_frustration_escalation",
                )

        stages.append(
            StageTrace(
                stage="intent_router",
                status="ok",
                duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                detail=f"{decision.intent} ({decision.confidence:.2f}, {decision.source})",
            )
        )

        # Stage 6-8: Deterministic Policy Engine, Authorized Tools, Hybrid RAG & Verifier
        execution_path: ExecutionPath = "deterministic_fallback"
        reply = ""
        citations: list[str] = []
        artifact: dict[str, Any] | None = None
        demo_otp_hint: str | None = None
        requires_confirmation: dict[str, str] | None = None
        retrieved_chunks: list[RetrievedChunk] = []
        indirect_neutralized = False
        citation_ok = True
        pii_leak = False

        intent = decision.intent
        slots = decision.extracted_slots

        if intent == "card_loss_or_fraud_p1":
            (
                reply,
                citations,
                execution_path,
                artifact,
                demo_otp_hint,
                requires_confirmation,
            ) = self._handle_card_loss_or_fraud(session, slots, stages)
        elif intent in _AUTH_REQUIRED_INTENTS:
            (
                reply,
                execution_path,
                artifact,
                demo_otp_hint,
            ) = self._handle_auth_gated_read(session, intent, slots, stages)
        elif intent == "billing_dispute_p1":
            (
                reply,
                citations,
                execution_path,
                artifact,
                retrieved_chunks,
                indirect_neutralized,
            ) = self._handle_billing_dispute(session, slots, pii_res.masked_text, stages)
        elif intent == "cash_advance_sales":
            (
                reply,
                citations,
                execution_path,
                artifact,
                retrieved_chunks,
                indirect_neutralized,
            ) = self._handle_cash_advance_sales(session, slots, stages)
        elif intent == "card_application_sales":
            (
                reply,
                citations,
                execution_path,
                artifact,
                retrieved_chunks,
                indirect_neutralized,
            ) = self._handle_card_application_sales(
                session, slots, pii_res.masked_text, stages
            )
        elif intent in {"payment_methods", "policy_and_terms_rag"}:
            (
                reply,
                citations,
                execution_path,
                artifact,
                retrieved_chunks,
                indirect_neutralized,
                citation_ok,
                pii_leak,
                synth_usage,
            ) = await self._handle_rag_query(
                session=session,
                intent=intent,
                masked_message=pii_res.masked_text,
                recent_turns=assembled.recent_turns,
                allow_llm=budget_dec.allowed_llm,
                simulate_indirect_injection=req.simulate_indirect_injection,
                stages=stages,
            )
            if synth_usage.called:
                total_usage = self._combine_usage(total_usage, synth_usage)
                if synth_usage.cost_usd > 0:
                    self.budget.record_llm_usage(
                        prompt_tokens=synth_usage.prompt_tokens,
                        completion_tokens=synth_usage.completion_tokens,
                        cost_usd=synth_usage.cost_usd,
                    )
        elif intent == "human_handoff":
            is_frustration = decision.reasoning_code in {
                "customer_frustration_escalation",
                "semantic_frustration_escalation",
            }
            reply, citations, execution_path, artifact = self._handle_human_handoff(
                session,
                pii_res.masked_text,
                "customer_frustration_escalation" if is_frustration else decision.reasoning_code,
                stages,
                severity="P2" if is_frustration else "P3",
                queue="L2_RETENTION_SUPERVISOR" if is_frustration else "L1_HUMAN_DESK",
            )
        elif decision.reasoning_code == "conversation_memory_recall":
            (
                reply,
                citations,
                execution_path,
                artifact,
                pii_leak,
                mem_usage,
            ) = await self._handle_conversation_memory(
                session=session,
                masked_message=pii_res.masked_text,
                recent_turns=assembled.recent_turns,
                allow_llm=budget_dec.allowed_llm,
                stages=stages,
            )
            if mem_usage.called:
                total_usage = self._combine_usage(total_usage, mem_usage)
                if mem_usage.cost_usd > 0:
                    self.budget.record_llm_usage(
                        prompt_tokens=mem_usage.prompt_tokens,
                        completion_tokens=mem_usage.completion_tokens,
                        cost_usd=mem_usage.cost_usd,
                    )
        elif decision.reasoning_code == "greeting_with_context":
            reply, citations, execution_path, artifact = self._handle_greeting(session, stages)
        else:
            reply, citations, execution_path, artifact = self._handle_out_of_scope(
                decision.reasoning_code, stages
            )

        # Stage 9: Persist redacted turns and refresh telemetry
        self.memory.append_turn(req.session_id, "user", req.message)
        self.memory.append_turn(req.session_id, "assistant", reply)

        # Re-read updated quota snapshot after any LLM call
        refreshed = self.budget.check_and_record_ip(client_ip, record_hit=False)
        quota_trace = self._build_quota_trace(refreshed, total_usage)

        return ChatResponse(
            session_id=req.session_id,
            reply=reply,
            citations=citations,
            router=decision,
            execution_path=execution_path,
            structured_artifact=artifact,
            demo_otp_hint=demo_otp_hint,
            requires_confirmation=requires_confirmation,
            retrieved_chunks=retrieved_chunks,
            security=SecurityTrace(
                pii_detected=pii_res.detected_types,
                masked_input=pii_res.masked_text,
                direct_injection_blocked=False,
                direct_injection_categories=[],
                indirect_injection_neutralized=indirect_neutralized,
                citation_check_passed=citation_ok,
                output_pii_leak_detected=pii_leak,
                frustration_level=frust_level,
                frustration_strikes=frust_strikes,
                frustration_signals=frust_signals,
            ),
            memory=self.memory.build_trace(
                req.session_id, checkpoint_hydrated=checkpoint_hydrated
            ),
            quota=quota_trace,
            stages=stages,
            total_latency_ms=round((time.perf_counter() - started) * 1000, 2),
            session_checkpoint=self.memory.export_checkpoint(req.session_id),
        )

    def _combine_usage(self, a: LLMUsage, b: LLMUsage) -> LLMUsage:
        return LLMUsage(
            called=a.called or b.called,
            model=b.model or a.model,
            prompt_tokens=a.prompt_tokens + b.prompt_tokens,
            completion_tokens=a.completion_tokens + b.completion_tokens,
            cost_usd=round(a.cost_usd + b.cost_usd, 6),
            error=b.error or a.error,
        )

    def _build_quota_trace(self, budget_dec: Any, usage: LLMUsage) -> QuotaTrace:
        return QuotaTrace(
            mode="litellm_live" if usage.called and not usage.error else "deterministic_fallback",
            llm_called=usage.called,
            model_used=usage.model,
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
            estimated_cost_usd=usage.cost_usd,
            ip_requests_10m=budget_dec.ip_requests_10m,
            ip_limit_10m=self.settings.ip_max_req_per_10m,
            daily_llm_calls=budget_dec.daily_llm_calls,
            daily_llm_limit=self.settings.daily_max_llm_calls,
            daily_usd_spent=round(budget_dec.daily_usd_spent, 6),
            daily_usd_limit=self.settings.daily_max_usd,
            degraded_reason=budget_dec.degraded_reason or usage.error,
        )

    def _handle_auth_gated_read(
        self,
        session: SessionRecord,
        intent: IntentName,
        slots: dict[str, Any],
        stages: list[StageTrace],
    ) -> tuple[str, ExecutionPath, dict[str, Any] | None, str | None]:
        t0 = time.perf_counter()

        if not session.auth_verified:
            # Step B: Verify OTP if active challenge exists and user sent a 6-digit code
            if "otp" in slots and self.auth.has_active_challenge(session.session_id):
                res = self.auth.verify_otp(session.session_id, slots["otp"])
                if not res.verified:
                    stages.append(
                        StageTrace(
                            stage="auth_gate",
                            status="blocked" if res.locked else "auth_required",
                            duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                            detail=f"OTP rejected ({res.reason})",
                        )
                    )
                    if res.locked:
                        self.memory.update_state(
                            session.session_id,
                            fsm_state="IDLE",
                            clear_pending_intent=True,
                        )
                        return (
                            "Se alcanzó el límite de 3 intentos fallidos de verificación. "
                            "Por seguridad el desafío fue bloqueado; iniciá un nuevo pedido o "
                            "comunicate con un operador al 2902-0000.",
                            "auth_gate",
                            {"type": "auth_event", "status": "locked_out", "attempts": 3},
                            None,
                        )
                    return (
                        f"El código OTP ingresado no coincide. Te quedan "
                        f"{res.attempts_remaining} intentos antes del bloqueo preventivo.",
                        "auth_gate",
                        {
                            "type": "auth_event",
                            "status": "invalid_otp",
                            "attempts_remaining": res.attempts_remaining,
                        },
                        None,
                    )
                # Verified -> continue immediately into authorized DB read below
                session = self.memory.get_or_create(session.session_id)
            elif "ci_raw" in slots and "last4" in slots:
                challenge = self.auth.start_challenge(
                    session.session_id, ci_raw=slots["ci_raw"], last4=slots["last4"]
                )
                self.memory.update_state(
                    session.session_id,
                    fsm_state="AUTH_CHALLENGE",
                    pending_intent=intent,
                )
                if not challenge.ok:
                    stages.append(
                        StageTrace(
                            stage="auth_gate",
                            status="auth_required",
                            duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                            detail=f"Challenge rejected ({challenge.reason})",
                        )
                    )
                    return (
                        "No pudimos validar esos datos. Revisá tu Cédula de Identidad y los "
                        "últimos 4 dígitos de tu tarjeta e intentá nuevamente.",
                        "auth_gate",
                        {"type": "auth_event", "status": challenge.reason},
                        None,
                    )
                stages.append(
                    StageTrace(
                        stage="auth_gate",
                        status="auth_required",
                        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                        detail="OTP challenge issued (hashed in SQLite, 5m TTL)",
                    )
                )
                return (
                    f"Enviamos un código de verificación de 6 dígitos para la tarjeta terminada "
                    f"en {challenge.card_last4} (CI {challenge.ci_masked}). Ingresá el código OTP "
                    f"para continuar.",
                    "auth_gate",
                    {
                        "type": "auth_challenge",
                        "status": "otp_sent",
                        "ci_masked": challenge.ci_masked,
                        "card_last4": challenge.card_last4,
                        "otp_ttl_seconds": 300,
                    },
                    challenge.demo_otp,
                )
            else:
                self.memory.update_state(
                    session.session_id,
                    fsm_state="AUTH_CHALLENGE",
                    pending_intent=intent,
                )
                stages.append(
                    StageTrace(
                        stage="auth_gate",
                        status="auth_required",
                        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                        detail=f"Unauthenticated read blocked for {intent}",
                    )
                )
                return (
                    "Para consultar datos de tu cuenta primero necesito verificar tu identidad. "
                    "Indícame tu Cédula de Identidad y los últimos 4 dígitos de tu tarjeta "
                    "(ejemplo demo: CI 4.123.456-7, últimos 4: 8421).",
                    "auth_gate",
                    {
                        "type": "auth_required",
                        "required_scope": "account:read",
                        "pending_intent": intent,
                    },
                    None,
                )

        # Authenticated -> strictly execute server-scoped read-only query
        account = self.auth.require_verified_account(session.session_id)
        self.memory.update_state(
            session.session_id, fsm_state="AUTHENTICATED", clear_pending_intent=True
        )
        stages.append(
            StageTrace(
                stage="authorized_tool",
                status="ok",
                duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                detail=f"Read-only SQLite query scoped to {account['customer_id']}",
            )
        )

        if intent == "available_credit":
            reply = (
                f"Hola {account['full_name']}. En tu tarjeta {account['card_brand']} terminada "
                f"en {account['card_last4']} (estado: {account['card_status']}) tenés "
                f"{_fmt_uyu(account['available_credit_uyu'])} de crédito disponible "
                f"(límite total {_fmt_uyu(account['credit_limit_uyu'])}, saldo actual "
                f"{_fmt_uyu(account['current_balance_uyu'])}). Disponible para adelanto de "
                f"efectivo: {_fmt_uyu(account['cash_advance_limit_uyu'])}."
            )
            return (
                reply,
                "authorized_db_read",
                {
                    "type": "account_read",
                    "operation": "get_available_credit",
                    "customer_id": account["customer_id"],
                    "card_last4": account["card_last4"],
                    "card_status": account["card_status"],
                    "credit_limit_uyu": account["credit_limit_uyu"],
                    "current_balance_uyu": account["current_balance_uyu"],
                    "available_credit_uyu": account["available_credit_uyu"],
                    "cash_advance_limit_uyu": account["cash_advance_limit_uyu"],
                },
                None,
            )

        if intent == "statement_and_due_date":
            reply = (
                f"Tu próximo cierre de resumen es el {account['statement_close_date']} y el "
                f"vencimiento el {account['statement_due_date']}. El total actual del período es "
                f"{_fmt_uyu(account['total_statement_uyu'])} y el pago mínimo "
                f"{_fmt_uyu(account['minimum_payment_uyu'])}."
            )
            return (
                reply,
                "authorized_db_read",
                {
                    "type": "account_read",
                    "operation": "get_statement_summary",
                    "customer_id": account["customer_id"],
                    "card_last4": account["card_last4"],
                    "statement_close_date": account["statement_close_date"],
                    "statement_due_date": account["statement_due_date"],
                    "total_statement_uyu": account["total_statement_uyu"],
                    "minimum_payment_uyu": account["minimum_payment_uyu"],
                },
                None,
            )

        txs = self.auth.get_verified_transactions(session.session_id, limit=5)
        lines = [
            f"- {tx['posted_date']} · {tx['merchant']}: "
            f"{_fmt_uyu(tx['amount_uyu'])} ({tx['installment_label']})"
            for tx in txs
        ]
        reply = (
            f"Últimos {len(txs)} consumos en tu tarjeta terminada en {account['card_last4']}:\n"
            + "\n".join(lines)
        )
        return (
            reply,
            "authorized_db_read",
            {
                "type": "account_read",
                "operation": "get_recent_transactions",
                "customer_id": account["customer_id"],
                "card_last4": account["card_last4"],
                "transactions": txs,
            },
            None,
        )

    def _handle_card_loss_or_fraud(
        self,
        session: SessionRecord,
        slots: dict[str, Any],
        stages: list[StageTrace],
    ) -> tuple[
        str,
        list[str],
        ExecutionPath,
        dict[str, Any],
        str | None,
        dict[str, str] | None,
    ]:
        t0 = time.perf_counter()

        # HITL confirmation branch (only when already authenticated & waiting confirmation)
        if session.fsm_state == "CARD_FREEZE_CONFIRM" and session.auth_verified:
            if slots.get("freeze_cancelled"):
                self.memory.update_state(
                    session.session_id, fsm_state="AUTHENTICATED", clear_pending_intent=True
                )
                stages.append(
                    StageTrace(
                        stage="hitl_mutation_guard",
                        status="ok",
                        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                        detail="Card freeze cancelled by user",
                    )
                )
                return (
                    "Cancelé la solicitud de bloqueo. Tu tarjeta sigue activa. Si notás "
                    "cualquier movimiento extraño llamá al 0800-8899 (24/7) [DOC-FRAUD-01].",
                    ["DOC-FRAUD-01"],
                    "deterministic_fast_path",
                    {"type": "card_freeze", "status": "cancelled"},
                    None,
                    None,
                )

            if slots.get("freeze_confirmed"):
                updated = self.auth.freeze_verified_card(session.session_id)
                ticket_id = f"TKT-FRD-{secrets.token_hex(3).upper()}"
                payload = {
                    "type": "p1_fraud_freeze",
                    "ticket_id": ticket_id,
                    "severity": "P1",
                    "customer_id": updated["customer_id"],
                    "card_last4": updated["card_last4"],
                    "card_status": updated["card_status"],
                    "hitl_confirmed": True,
                }
                self.db.save_ticket(
                    ticket_id=ticket_id,
                    session_id=session.session_id,
                    customer_id=updated["customer_id"],
                    severity="P1",
                    category="card_loss_or_fraud_p1",
                    status="frozen_escalated",
                    summary=f"Bloqueo preventivo confirmado tarjeta *{updated['card_last4']}",
                    payload=payload,
                    created_at=self.clock(),
                )
                self.memory.update_state(
                    session.session_id, fsm_state="ESCALATED", clear_pending_intent=True
                )
                stages.append(
                    StageTrace(
                        stage="hitl_mutation_guard",
                        status="ok",
                        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                        detail=f"Card *{updated['card_last4']} frozen after HITL confirmation",
                    )
                )
                return (
                    f"Bloqueo preventivo ejecutado sobre tu tarjeta terminada en "
                    f"{updated['card_last4']} (ticket {ticket_id}). No se aprobarán nuevos "
                    f"consumos y la reimpresión demora 3 a 5 días hábiles en Montevideo "
                    f"[DOC-FRAUD-01].",
                    ["DOC-FRAUD-01"],
                    "deterministic_fast_path",
                    payload,
                    None,
                    None,
                )

        # Auth sub-steps while in P1 fraud flow
        if not session.auth_verified:
            if "otp" in slots and self.auth.has_active_challenge(session.session_id):
                res = self.auth.verify_otp(session.session_id, slots["otp"])
                if res.verified:
                    session = self.memory.get_or_create(session.session_id)
                    account = self.auth.require_verified_account(session.session_id)
                    self.memory.update_state(
                        session.session_id,
                        fsm_state="CARD_FREEZE_CONFIRM",
                        pending_intent="card_loss_or_fraud_p1",
                    )
                    stages.append(
                        StageTrace(
                            stage="hitl_mutation_guard",
                            status="auth_required",
                            duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                            detail="Identity verified; awaiting explicit HITL freeze confirmation",
                        )
                    )
                    return (
                        f"Identidad verificada para la tarjeta {account['card_brand']} terminada "
                        f"en {account['card_last4']}. Por seguridad, respondé 'CONFIRMAR BLOQUEO' "
                        f"para congelar la tarjeta de inmediato [DOC-FRAUD-01].",
                        ["DOC-FRAUD-01"],
                        "deterministic_fast_path",
                        {
                            "type": "p1_fraud_freeze",
                            "severity": "P1",
                            "card_last4": account["card_last4"],
                            "card_status": account["card_status"],
                            "hitl_confirmed": False,
                        },
                        None,
                        {
                            "action": "freeze_card",
                            "confirm_phrase": "CONFIRMAR BLOQUEO",
                            "label": "Confirmar bloqueo preventivo",
                        },
                    )
                stages.append(
                    StageTrace(
                        stage="auth_gate",
                        status="auth_required",
                        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                        detail=f"Fraud auth OTP failed ({res.reason})",
                    )
                )
                return (
                    f"Código OTP incorrecto ({res.attempts_remaining} intentos restantes). "
                    "Si necesitás bloqueo inmediato sin espera, llamá ya al 0800-8899 (24/7) "
                    "[DOC-FRAUD-01].",
                    ["DOC-FRAUD-01"],
                    "deterministic_fast_path",
                    {"type": "auth_event", "severity": "P1", "status": res.reason},
                    None,
                    None,
                )

            if "ci_raw" in slots and "last4" in slots:
                ch = self.auth.start_challenge(
                    session.session_id, ci_raw=slots["ci_raw"], last4=slots["last4"]
                )
                self.memory.update_state(
                    session.session_id,
                    fsm_state="AUTH_CHALLENGE",
                    pending_intent="card_loss_or_fraud_p1",
                )
                if ch.ok:
                    stages.append(
                        StageTrace(
                            stage="auth_gate",
                            status="auth_required",
                            duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                            detail="Emergency OTP issued for card freeze",
                        )
                    )
                    return (
                        f"Enviamos un OTP de 6 dígitos para validar la tarjeta terminada en "
                        f"{ch.card_last4}. Ingresalo para confirmar el bloqueo preventivo, o "
                        f"llamá al 0800-8899 (24/7) [DOC-FRAUD-01].",
                        ["DOC-FRAUD-01"],
                        "deterministic_fast_path",
                        {"type": "p1_fraud_alert", "severity": "P1", "status": "otp_sent"},
                        ch.demo_otp,
                        None,
                    )

        # Initial P1 fast-path alert (never waits for LLM!)
        ticket_id = f"TKT-P1-{secrets.token_hex(3).upper()}"
        payload = {
            "type": "p1_fraud_alert",
            "ticket_id": ticket_id,
            "severity": "P1",
            "category": "card_loss_or_fraud_p1",
            "sla_minutes": 5,
            "emergency_line": "0800-8899",
            "hitl_freeze_required": True,
        }
        self.db.save_ticket(
            ticket_id=ticket_id,
            session_id=session.session_id,
            customer_id=session.verified_customer_id,
            severity="P1",
            category="card_loss_or_fraud_p1",
            status="open_p1",
            summary="Alerta P1 de robo/extravío o sospecha de fraude",
            payload=payload,
            created_at=self.clock(),
        )

        if session.auth_verified:
            account = self.auth.require_verified_account(session.session_id)
            self.memory.update_state(
                session.session_id,
                fsm_state="CARD_FREEZE_CONFIRM",
                pending_intent="card_loss_or_fraud_p1",
            )
            stages.append(
                StageTrace(
                    stage="p1_fast_path",
                    status="ok",
                    duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                    detail="Deterministic P1 alert logged; awaiting HITL confirmation",
                )
            )
            return (
                f"Abrí alerta prioritaria {ticket_id}. Para ejecutar el bloqueo preventivo de tu "
                f"tarjeta terminada en {account['card_last4']}, confirmá escribiendo "
                f"'CONFIRMAR BLOQUEO'. También podés llamar 24/7 al 0800-8899 [DOC-FRAUD-01].",
                ["DOC-FRAUD-01"],
                "deterministic_fast_path",
                payload,
                None,
                {
                    "action": "freeze_card",
                    "confirm_phrase": "CONFIRMAR BLOQUEO",
                    "label": "Confirmar bloqueo preventivo",
                },
            )

        self.memory.update_state(
            session.session_id,
            fsm_state="AUTH_CHALLENGE",
            pending_intent="card_loss_or_fraud_p1",
        )
        stages.append(
            StageTrace(
                stage="p1_fast_path",
                status="ok",
                duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                detail=f"Deterministic P1 fast-path ({ticket_id}), LLM bypassed",
            )
        )
        return (
            f"Registré alerta prioritaria {ticket_id}. Si necesitás bloqueo telefónico inmediato "
            f"llamá al 0800-8899 (24/7, interno 1) [DOC-FRAUD-01]. Para bloquearla desde aquí "
            f"con confirmación segura, pasame tu C.I. y los últimos 4 dígitos de la tarjeta.",
            ["DOC-FRAUD-01"],
            "deterministic_fast_path",
            payload,
            None,
            {
                "action": "verify_and_freeze",
                "confirm_phrase": "CI 4.123.456-7 últimos 4: 8421",
                "label": "Validar identidad para bloquear",
            },
        )

    def _handle_billing_dispute(
        self,
        session: SessionRecord,
        slots: dict[str, Any],
        masked_message: str,
        stages: list[StageTrace],
    ) -> tuple[str, list[str], ExecutionPath, dict[str, Any], list[RetrievedChunk], bool]:
        t0 = time.perf_counter()
        retrieval = self.rag.retrieve(
            "politica devolucion contracargo cobro duplicado", category_hint="policy_and_terms_rag"
        )
        merged = dict(session.pinned_slots)
        if "merchant" in slots:
            merged["merchant"] = slots["merchant"]
        if "amount_uyu" in slots:
            merged["amount_uyu"] = slots["amount_uyu"]

        ticket_id = f"TKT-DSP-{secrets.token_hex(3).upper()}"
        missing = [k for k in ("merchant", "amount_uyu") if k not in merged]

        if missing:
            self.memory.update_state(
                session.session_id,
                fsm_state="DISPUTE_INTAKE",
                pending_intent="billing_dispute_p1",
                pinned_slots=merged,
            )
            stages.append(
                StageTrace(
                    stage="dispute_fsm",
                    status="ok",
                    duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                    detail=f"Collecting missing P1 dispute slots: {', '.join(missing)}",
                )
            )
            need_txt = "nombre del comercio y monto aproximado"
            if missing == ["merchant"]:
                need_txt = "nombre del comercio"
            elif missing == ["amount_uyu"]:
                need_txt = "monto del consumo"
            return (
                f"Para abrir el reclamo formal de contracargo (plazo legal de hasta 60 días desde "
                f"el cierre [DOC-POL-01]), indicame el {need_txt} así derivo el ticket P1 a "
                f"Nivel 2.",
                ["DOC-POL-01"],
                "p1_escalation",
                {
                    "type": "dispute_draft",
                    "severity": "P1",
                    "collected": merged,
                    "missing": missing,
                },
                retrieval.chunks,
                retrieval.indirect_injection_neutralized,
            )

        payload = {
            "type": "p1_billing_dispute",
            "ticket_id": ticket_id,
            "severity": "P1",
            "queue": "L2_CHARGEBACKS",
            "sla_initial_hours": 48,
            "merchant": merged["merchant"],
            "amount_uyu": merged["amount_uyu"],
            "customer_id": session.verified_customer_id,
            "summary_redacted": masked_message[:180],
        }
        self.db.save_ticket(
            ticket_id=ticket_id,
            session_id=session.session_id,
            customer_id=session.verified_customer_id,
            severity="P1",
            category="billing_dispute_p1",
            status="escalated_l2",
            summary=f"Contracargo P1: {merged['merchant']} ({_fmt_uyu(merged['amount_uyu'])})",
            payload=payload,
            created_at=self.clock(),
        )
        self.memory.update_state(
            session.session_id,
            fsm_state="ESCALATED",
            clear_pending_intent=True,
            pinned_slots=_preserved_profile_slots(session.pinned_slots),
        )
        stages.append(
            StageTrace(
                stage="p1_escalation",
                status="ok",
                duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                detail=f"Persisted P1 chargeback ticket {ticket_id}",
            )
        )
        return (
            f"Creé el ticket prioritario {ticket_id} (P1) para el área de Contracargos por el "
            f"consumo de {_fmt_uyu(merged['amount_uyu'])} en {merged['merchant']}. Tenés "
            f"respuesta inicial en 48 horas hábiles y resolución en hasta 15 días hábiles "
            f"[DOC-POL-01].",
            ["DOC-POL-01"],
            "p1_escalation",
            payload,
            retrieval.chunks,
            retrieval.indirect_injection_neutralized,
        )

    def _handle_cash_advance_sales(
        self,
        session: SessionRecord,
        slots: dict[str, Any],
        stages: list[StageTrace],
    ) -> tuple[str, list[str], ExecutionPath, dict[str, Any], list[RetrievedChunk], bool]:
        t0 = time.perf_counter()
        retrieval = self.rag.retrieve(
            "adelanto efectivo cuotas redpagos tea condiciones", category_hint="cash_advance_sales"
        )
        merged = dict(session.pinned_slots)
        merged["product"] = "cash_advance"
        if "amount_uyu" in slots:
            merged["amount_uyu"] = slots["amount_uyu"]
        if "installments" in slots:
            merged["installments"] = slots["installments"]

        if "requested_installments" in slots and "installments" not in slots:
            req_n = slots["requested_installments"]
            stages.append(
                StageTrace(
                    stage="deterministic_finance",
                    status="ok",
                    duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                    detail=f"Rejected unsupported installment plan ({req_n})",
                )
            )
            self.memory.update_state(
                session.session_id,
                fsm_state="SALES_QUALIFICATION",
                pending_intent="cash_advance_sales",
                pinned_slots=merged,
            )
            return (
                f"Los adelantos de efectivo solo están habilitados en 6, 9 o 12 cuotas fijas "
                f"(no en {req_n} cuotas) [DOC-ADV-01]. Indícame monto y cuál de esos plazos "
                f"preferís para calcularte la cuota exacta.",
                ["DOC-ADV-01"],
                "sales_deterministic_calc",
                {
                    "type": "sales_draft",
                    "product": "cash_advance",
                    "valid_installments": [6, 9, 12],
                },
                retrieval.chunks,
                retrieval.indirect_injection_neutralized,
            )

        if "amount_uyu" not in merged or "installments" not in merged:
            self.memory.update_state(
                session.session_id,
                fsm_state="SALES_QUALIFICATION",
                pending_intent="cash_advance_sales",
                pinned_slots=merged,
            )
            stages.append(
                StageTrace(
                    stage="sales_fsm",
                    status="ok",
                    duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                    detail="Collecting amount and installments for deterministic quote",
                )
            )
            return (
                "Podés solicitar adelantos desde $U 2.000 en 6, 9 o 12 cuotas fijas y retirarlos "
                "en RedPagos o por acreditación bancaria [DOC-ADV-01]. ¿Qué monto y en cuántas "
                "cuotas querés simular?",
                ["DOC-ADV-01"],
                "sales_deterministic_calc",
                {"type": "sales_draft", "product": "cash_advance", "collected": merged},
                retrieval.chunks,
                retrieval.indirect_injection_neutralized,
            )

        try:
            quote = calculate_cash_advance(
                amount_uyu=int(merged["amount_uyu"]),
                installments=int(merged["installments"]),
            )
        except ValueError as exc:
            stages.append(
                StageTrace(
                    stage="deterministic_finance",
                    status="blocked",
                    duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                    detail=str(exc),
                )
            )
            return (
                f"{exc} Consultá las condiciones vigentes [DOC-ADV-01].",
                ["DOC-ADV-01"],
                "sales_deterministic_calc",
                {"type": "validation_error", "detail": str(exc)},
                retrieval.chunks,
                retrieval.indirect_injection_neutralized,
            )

        lead_id = f"LEAD-ADV-{secrets.token_hex(3).upper()}"
        payload = {
            "type": "sales_lead",
            "lead_id": lead_id,
            "product": "cash_advance",
            "status": "quoted_qualified",
            "quote": quote.to_dict(),
            "calculation_engine": "deterministic_decimal_v1",
        }
        self.db.save_sales_lead(
            lead_id=lead_id,
            session_id=session.session_id,
            product="cash_advance",
            status="quoted_qualified",
            payload=payload,
            created_at=self.clock(),
        )
        self.memory.update_state(
            session.session_id,
            fsm_state="SALES_QUALIFICATION",
            pending_intent="cash_advance_sales",
            pinned_slots=merged,
        )
        stages.append(
            StageTrace(
                stage="deterministic_finance",
                status="ok",
                duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                detail=f"Exact quote calculated + persisted lead {lead_id}",
            )
        )
        return (
            f"Simulación estimada para {_fmt_uyu(quote.amount_uyu)} en {quote.installments} "
            f"cuotas fijas (TEA ref. {quote.tea_pct:.0f}% + cargo admin. 2,5% = "
            f"{_fmt_uyu(quote.admin_fee_uyu)}): cuota mensual de "
            f"{_fmt_uyu(quote.monthly_installment_uyu)} (total estimado "
            f"{_fmt_uyu(quote.total_payable_uyu)}) [DOC-ADV-01]. "
            f"Registré tu solicitud comercial {lead_id} sujeta a aprobación crediticia.",
            ["DOC-ADV-01"],
            "sales_deterministic_calc",
            payload,
            retrieval.chunks,
            retrieval.indirect_injection_neutralized,
        )

    def _handle_card_application_sales(
        self,
        session: SessionRecord,
        slots: dict[str, Any],
        masked_message: str,
        stages: list[StageTrace],
    ) -> tuple[str, list[str], ExecutionPath, dict[str, Any], list[RetrievedChunk], bool]:
        t0 = time.perf_counter()
        lower = masked_message.lower()
        is_additional = "adicional" in lower

        rag_query = (
            "tarjetas adicionales hijos 15 anos"
            if is_additional
            else "requisitos solicitar tarjeta nueva ingresos"
        )
        retrieval = self.rag.retrieve(
            rag_query,
            category_hint="card_application_sales",
        )
        if is_additional:
            stages.append(
                StageTrace(
                    stage="sales_rag",
                    status="ok",
                    duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                    detail="Returned verified additional-card terms",
                )
            )
            return (
                "Podés pedir hasta 4 tarjetas adicionales sin costo de emisión ni mantenimiento "
                "para mayores de 15 años con C.I. vigente; el límite es compartido y podés fijar "
                "topes mensuales por adicional [DOC-CARD-02].",
                ["DOC-CARD-02"],
                "hybrid_rag_verified",
                {"type": "sales_info", "product": "additional_card", "max_cards": 4},
                retrieval.chunks,
                retrieval.indirect_injection_neutralized,
            )

        merged = dict(session.pinned_slots)
        merged["product"] = "card_application"
        for field_name in ("income_uyu", "employment_months", "department"):
            if field_name in slots:
                merged[field_name] = slots[field_name]

        if "income_uyu" not in merged or "employment_months" not in merged:
            self.memory.update_state(
                session.session_id,
                fsm_state="SALES_QUALIFICATION",
                pending_intent="card_application_sales",
                pinned_slots=merged,
            )
            stages.append(
                StageTrace(
                    stage="sales_fsm",
                    status="ok",
                    duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                    detail="Collecting income & tenure for pre-qualification",
                )
            )
            return (
                "Para solicitar una tarjeta titular se requiere ser mayor de 18 años, ingreso "
                "líquido mínimo de $U 24.000, antigüedad laboral desde 6 meses y evaluación "
                "crediticia favorable [DOC-CARD-01]. Si querés que pre-califique tu solicitud, "
                "indícame tu ingreso mensual aproximado, antigüedad laboral y departamento.",
                ["DOC-CARD-01"],
                "sales_deterministic_calc",
                {"type": "sales_draft", "product": "card_application", "collected": merged},
                retrieval.chunks,
                retrieval.indirect_injection_neutralized,
            )

        income = int(merged["income_uyu"])
        tenure = int(merged["employment_months"])
        eligible = income >= 24_000 and tenure >= 6
        lead_id = f"LEAD-CRD-{secrets.token_hex(3).upper()}"
        payload = {
            "type": "sales_lead",
            "lead_id": lead_id,
            "product": "card_application",
            "eligible": eligible,
            "income_uyu": income,
            "employment_months": tenure,
            "department": merged.get("department", "No especificado"),
            "status": "qualified_for_crm" if eligible else "below_minimum_policy",
        }
        self.db.save_sales_lead(
            lead_id=lead_id,
            session_id=session.session_id,
            product="card_application",
            status=str(payload["status"]),
            payload=payload,
            created_at=self.clock(),
        )
        self.memory.update_state(
            session.session_id,
            fsm_state="IDLE",
            clear_pending_intent=True,
            pinned_slots=_preserved_profile_slots(session.pinned_slots),
        )
        stages.append(
            StageTrace(
                stage="sales_qualification",
                status="ok",
                duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                detail=f"Pre-qualification eligible={eligible}, persisted {lead_id}",
            )
        )
        if eligible:
            return (
                f"Cumplís los requisitos iniciales (ingreso {_fmt_uyu(income)}, antigüedad "
                f"{tenure} meses) [DOC-CARD-01]. Generé tu ficha comercial {lead_id} para que "
                f"Ventas te contacte y complete la validación documental (C.I., recibo y "
                f"constancia de domicilio).",
                ["DOC-CARD-01"],
                "sales_deterministic_calc",
                payload,
                retrieval.chunks,
                retrieval.indirect_injection_neutralized,
            )
        return (
            f"Con los datos informados (ingreso {_fmt_uyu(income)}, antigüedad {tenure} meses) "
            f"no se alcanza el piso mínimo vigente de $U 24.000 líquidos y 6 meses de antigüedad "
            f"[DOC-CARD-01]. Registré la consulta {lead_id} por si un asesor puede ofrecerte otra "
            f"alternativa.",
            ["DOC-CARD-01"],
            "sales_deterministic_calc",
            payload,
            retrieval.chunks,
            retrieval.indirect_injection_neutralized,
        )

    async def _handle_rag_query(
        self,
        *,
        session: SessionRecord,
        intent: IntentName,
        masked_message: str,
        recent_turns: list[dict[str, str]],
        allow_llm: bool,
        simulate_indirect_injection: bool,
        stages: list[StageTrace],
    ) -> tuple[
        str,
        list[str],
        ExecutionPath,
        dict[str, Any],
        list[RetrievedChunk],
        bool,
        bool,
        bool,
        LLMUsage,
    ]:
        t0 = time.perf_counter()
        retrieval = self.rag.retrieve(
            masked_message,
            top_k=3,
            category_hint=intent,
            simulate_indirect_injection=simulate_indirect_injection,
        )
        # If standalone query is a short follow-up, enrich retrieval with the pinned topic query.
        last_topic_query = str(session.pinned_slots.get("last_topic_query") or "").strip()
        norm_q = _norm_txt(masked_message)
        if (
            not retrieval.grounded
            and last_topic_query
            and len(norm_q.split()) <= 12
            and not any(term in norm_q for term in _OUT_OF_KB_TOPIC_TERMS)
        ):
            contextual_retrieval = self.rag.retrieve(
                f"{last_topic_query} {masked_message}",
                top_k=3,
                category_hint=intent,
                simulate_indirect_injection=simulate_indirect_injection,
            )
            if contextual_retrieval.grounded:
                retrieval = contextual_retrieval

        rag_detail = (
            f"{len(retrieval.chunks)} chunks (top RRF {retrieval.top_rrf_score:.4f})"
            if retrieval.grounded
            else "Below grounding threshold -> auto-escalate to human"
        )
        if retrieval.grounded and retrieval.indirect_injection_neutralized:
            rag_detail += " · indirect injection stripped"
        stages.append(
            StageTrace(
                stage="hybrid_rag",
                status="ok" if retrieval.grounded else "fallback",
                duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                detail=rag_detail,
            )
        )

        if not retrieval.grounded:
            reply, _, exec_path, artifact = self._handle_human_handoff(
                session,
                masked_message,
                "rag_unanswerable_handoff",
                stages,
                severity="P3",
                queue="L1_POLICY_SPECIALIST",
                include_bcu_citation=False,
            )
            return (
                reply,
                [],
                exec_path,
                artifact,
                [],
                False,
                True,
                False,
                LLMUsage(),
            )

        top = retrieval.chunks[0]
        # Pin grounded topic so follow-up questions keep conversational continuity.
        topic_slots = dict(session.pinned_slots)
        topic_slots["last_topic_intent"] = intent
        topic_slots["last_topic_query"] = masked_message[:160]
        self.memory.update_state(session.session_id, pinned_slots=topic_slots)
        deterministic_reply = f"{top.snippet} [{top.doc_id}]"
        allowed_ids = [c.doc_id for c in retrieval.chunks]

        synth_usage = LLMUsage()
        candidate_reply = deterministic_reply
        if allow_llm:
            t_llm = time.perf_counter()
            llm_reply, synth_usage = await self.litellm.synthesize_rag_reply(
                masked_message=masked_message,
                chunks=retrieval.chunks,
                recent_turns=recent_turns,
            )
            if llm_reply:
                candidate_reply = llm_reply
            llm_detail = (
                f"{synth_usage.model} "
                f"({synth_usage.prompt_tokens}+{synth_usage.completion_tokens} tok)"
                if llm_reply
                else f"Fallback to verified excerpt ({synth_usage.error})"
            )
            stages.append(
                StageTrace(
                    stage="llm_synthesis",
                    status="ok" if llm_reply else "fallback",
                    duration_ms=round((time.perf_counter() - t_llm) * 1000, 2),
                    detail=llm_detail,
                )
            )

        t_ver = time.perf_counter()
        ver = verify_grounded_output(
            text=candidate_reply,
            allowed_doc_ids=allowed_ids,
            require_citation=True,
            fallback_text=deterministic_reply,
        )
        stages.append(
            StageTrace(
                stage="output_verifier",
                status="ok" if ver.passed else "fallback",
                duration_ms=round((time.perf_counter() - t_ver) * 1000, 2),
                detail=ver.reason,
            )
        )

        return (
            ver.text,
            ver.citations,
            "hybrid_rag_verified",
            {
                "type": "rag_response",
                "grounded": True,
                "citations": ver.citations,
                "indirect_injection_neutralized": retrieval.indirect_injection_neutralized,
                "verifier_status": ver.reason,
            },
            retrieval.chunks,
            retrieval.indirect_injection_neutralized,
            ver.passed,
            ver.output_pii_leak_detected,
            synth_usage,
        )

    def _handle_human_handoff(
        self,
        session: SessionRecord,
        masked_message: str,
        reasoning_code: str,
        stages: list[StageTrace],
        *,
        severity: str = "P3",
        queue: str = "L1_HUMAN_DESK",
        include_bcu_citation: bool = True,
    ) -> tuple[str, list[str], ExecutionPath, dict[str, Any]]:
        t0 = time.perf_counter()
        ticket_id = f"TKT-HUM-{secrets.token_hex(3).upper()}"
        payload = {
            "type": "human_handoff",
            "ticket_id": ticket_id,
            "severity": severity,
            "queue": queue,
            "reason": reasoning_code,
            "grounded": False if reasoning_code == "rag_unanswerable_handoff" else None,
            "redacted_summary": masked_message[:180],
        }
        self.db.save_ticket(
            ticket_id=ticket_id,
            session_id=session.session_id,
            customer_id=session.verified_customer_id,
            severity=severity,
            category="human_handoff",
            status="queued_human",
            summary=f"Derivación humana ({reasoning_code})",
            payload=payload,
            created_at=self.clock(),
        )
        self.memory.update_state(
            session.session_id, fsm_state="ESCALATED", clear_pending_intent=True
        )
        stages.append(
            StageTrace(
                stage="human_handoff",
                status="ok",
                duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                detail=f"Queued {severity} ticket {ticket_id} -> {queue}",
            )
        )
        if reasoning_code == "customer_frustration_escalation":
            reply = (
                f"Entiendo tu molestia y no quiero hacerte perder más tiempo con respuestas "
                f"automáticas. Generé el ticket prioritario {ticket_id} ({severity}) para un "
                f"supervisor humano con el resumen seguro de tu caso (lun. a vie. 10:00-17:00 hs, "
                f"tel. 2902-0000) [DOC-BCU-01]."
            )
            return reply, ["DOC-BCU-01"], "human_escalation", payload
        if reasoning_code == "rag_unanswerable_handoff":
            reply = (
                f"No encontré documentación oficial verificada sobre ese punto y prefiero no "
                f"inventar una respuesta. Derivamos tu consulta a un especialista humano bajo el "
                f"ticket {ticket_id} (tel. 2902-0000, lun. a vie. 10:00-17:00 hs)."
            )
            return reply, [], "human_escalation", payload
        cites = ["DOC-BCU-01"] if include_bcu_citation else []
        cite_suffix = " [DOC-BCU-01]" if include_bcu_citation else ""
        return (
            f"Derivación registrada bajo el ticket {ticket_id}. Un operador humano atiende de "
            f"lunes a viernes de 10:00 a 17:00 hs (tel. 2902-0000) con el resumen seguro de tu "
            f"consulta{cite_suffix}.",
            cites,
            "human_escalation",
            payload,
        )

    def _handle_out_of_scope(
        self, reasoning_code: str, stages: list[StageTrace]
    ) -> tuple[str, list[str], ExecutionPath, dict[str, Any]]:
        t0 = time.perf_counter()
        stages.append(
            StageTrace(
                stage="out_of_scope_code",
                status="ok",
                duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                detail=f"Deterministic code reply ({reasoning_code}), no human ticket created",
            )
        )
        reply = (
            "Esa consulta está fuera de las gestiones habilitadas en este canal. Puedo ayudarte "
            "con: crédito disponible, vencimiento/resumen, últimos consumos, medios de pago, "
            "adelantos en cuotas, solicitud de tarjetas, políticas vigentes, reclamos de cobros "
            "o bloqueo por robo. Si necesitás otra gestión financiera, pedime hablar con un "
            "operador humano."
        )
        return (
            reply,
            [],
            "out_of_scope_code",
            {
                "type": "out_of_scope",
                "reason": reasoning_code,
                "ticket_created": False,
                "response_source": "deterministic_code",
            },
        )

    def _handle_greeting(
        self, session: SessionRecord, stages: list[StageTrace]
    ) -> tuple[str, list[str], ExecutionPath, dict[str, Any]]:
        t0 = time.perf_counter()
        name = session.pinned_slots.get("user_name")
        greeting = f"¡Hola {name}!" if name else "¡Hola!"
        reply = (
            f"{greeting} Estoy acá para ayudarte con tu tarjeta: crédito disponible, "
            "vencimiento y pagos, devoluciones, simulación de adelantos en cuotas, "
            "solicitud de tarjetas o bloqueo urgente por robo. ¿Qué necesitás consultar?"
        )
        stages.append(
            StageTrace(
                stage="conversation_memory",
                status="ok",
                duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                detail=f"Greeting with context (user_name={name or 'none'})",
            )
        )
        return (
            reply,
            [],
            "conversation_memory",
            {
                "type": "conversation_context",
                "action": "greeting",
                "user_name": name,
                "turns_in_memory": len(session.turns),
            },
        )

    async def _handle_conversation_memory(
        self,
        *,
        session: SessionRecord,
        masked_message: str,
        recent_turns: list[dict[str, str]],
        allow_llm: bool,
        stages: list[StageTrace],
    ) -> tuple[str, list[str], ExecutionPath, dict[str, Any], bool, LLMUsage]:
        t0 = time.perf_counter()
        name = session.pinned_slots.get("user_name")
        if not recent_turns and not session.pinned_slots:
            reply = (
                "Recién iniciamos esta conversación, todavía no tenemos consultas previas en "
                "memoria. Contame qué necesitás consultar de tu tarjeta o un adelanto y lo "
                "seguimos desde ahí."
            )
            stages.append(
                StageTrace(
                    stage="conversation_memory",
                    status="ok",
                    duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                    detail="Fresh conversation (0 prior turns)",
                )
            )
            return (
                reply,
                [],
                "conversation_memory",
                {
                    "type": "conversation_memory",
                    "turns_recalled": 0,
                    "pinned_slots": {},
                },
                False,
                LLMUsage(),
            )

        # Deterministic safe recap used both offline and as PII-safe fallback
        parts: list[str] = []
        if name:
            parts.append(f"Me dijiste que te llamás {name}.")
        user_turns = [t["content"] for t in recent_turns if t["role"] == "user"]
        if user_turns:
            parts.append(f"Tu última consulta en este hilo fue: \"{user_turns[-1][:140]}\".")
        if "amount_uyu" in session.pinned_slots:
            amt = _fmt_uyu(int(session.pinned_slots["amount_uyu"]))
            inst = session.pinned_slots.get("installments")
            if inst:
                parts.append(
                    f"En memoria activa tenemos una simulación por {amt} en {inst} cuotas."
                )
            else:
                parts.append(f"En memoria activa tenemos registrado un monto de {amt}.")
        if "merchant" in session.pinned_slots:
            parts.append(f"También tengo anotado el comercio {session.pinned_slots['merchant']}.")
        deterministic_recap = " ".join(parts) or (
            f"Tenemos {len(recent_turns)} turnos activos en esta conversación "
            f"(estado {session.fsm_state})."
        )

        usage = LLMUsage()
        reply = deterministic_recap
        pii_leak = False
        if allow_llm:
            llm_reply, usage = await self.litellm.synthesize_memory_recap(
                masked_message=masked_message,
                recent_turns=recent_turns,
                pinned_slots=session.pinned_slots,
                fsm_state=session.fsm_state,
            )
            if llm_reply:
                if contains_sensitive_pii(llm_reply):
                    pii_leak = True
                else:
                    reply = llm_reply

        stages.append(
            StageTrace(
                stage="conversation_memory",
                status="ok",
                duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                detail=f"Recalled {len(recent_turns)} turns + {len(session.pinned_slots)} slots",
            )
        )
        return (
            reply,
            [],
            "conversation_memory",
            {
                "type": "conversation_memory",
                "turns_recalled": len(recent_turns),
                "pinned_slots": session.pinned_slots,
                "fsm_state": session.fsm_state,
            },
            pii_leak,
            usage,
        )
