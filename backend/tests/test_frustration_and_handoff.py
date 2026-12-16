"""TDD tests for frustration/anger escalation, out_of_scope code replies, and RAG handoff."""

from __future__ import annotations

import json

import httpx
import pytest

from backend.app.config import Settings
from backend.app.core.litellm_client import LiteLLMClient
from backend.app.core.orchestrator import ChatOrchestrator
from backend.app.db import Database
from backend.app.schemas import ChatRequest
from backend.app.security.frustration import detect_frustration


def _make_orchestrator(
    settings: Settings | None = None, litellm_client: LiteLLMClient | None = None
) -> tuple[ChatOrchestrator, Database]:
    cfg = settings or Settings(db_path=":memory:", litellm_api_key="")
    db = Database(":memory:")
    return ChatOrchestrator(db=db, settings=cfg, litellm_client=litellm_client), db


def test_frustration_detector_flags_anger_regulatory_threat_and_ignores_polite_queries():
    severe = detect_frustration(
        "Son unos estafadores, hace una semana reclamo y voy a denunciarlos al BCU!!!"
    )
    assert severe.level == "high"
    assert severe.escalate_immediately is True
    assert "regulatory_threat" in severe.signals

    moderate = detect_frustration("Ya te pregunté esto antes y no me sirve esa respuesta")
    assert moderate.level == "moderate"
    assert moderate.escalate_immediately is False

    calm = detect_frustration("Hola, ¿dónde puedo pagar mi tarjeta en Montevideo?")
    assert calm.level == "low"
    assert calm.escalate_immediately is False


@pytest.mark.anyio
async def test_out_of_scope_replies_from_code_without_llm_or_human_ticket():
    orch, db = _make_orchestrator()
    res = await orch.handle(
        ChatRequest(
            session_id="sess_oos_1",
            message="¿Me pasás una receta rápida de torta de chocolate?",
        )
    )
    assert res.router.intent == "out_of_scope"
    assert res.execution_path == "out_of_scope_code"
    assert res.quota.llm_called is False
    assert res.citations == []
    assert res.structured_artifact is not None
    assert res.structured_artifact["ticket_created"] is False

    # Must NOT pollute human queue table
    ticket = db.fetch_one("SELECT * FROM tickets WHERE session_id = 'sess_oos_1'")
    assert ticket is None


@pytest.mark.anyio
async def test_high_anger_delegates_to_human_p2_while_stolen_card_still_runs_p1_first():
    orch, db = _make_orchestrator()

    angry = await orch.handle(
        ChatRequest(
            session_id="sess_angry_1",
            message="Son una vergüenza, me tienen podrido, voy a ir a Defensa del Consumidor",
        )
    )
    assert angry.router.intent == "human_handoff"
    assert angry.execution_path == "human_escalation"
    assert angry.security.frustration_level == "high"
    assert angry.structured_artifact is not None
    assert angry.structured_artifact["severity"] == "P2"
    assert angry.structured_artifact["reason"] == "customer_frustration_escalation"
    row = db.fetch_one("SELECT * FROM tickets WHERE session_id = 'sess_angry_1'")
    assert row is not None and row["severity"] == "P2"

    # Critical safety invariant: angry customer with a STOLEN CARD must still hit P1 fraud protocol
    angry_stolen = await orch.handle(
        ChatRequest(
            session_id="sess_angry_stolen",
            message="La puta madre me robaron la tarjeta recién, son un desastre bloqueala ya!!!",
        )
    )
    assert angry_stolen.router.intent == "card_loss_or_fraud_p1"
    assert angry_stolen.execution_path == "deterministic_fast_path"
    assert "0800-8899" in angry_stolen.reply


@pytest.mark.anyio
async def test_two_moderate_dissatisfaction_turns_accumulate_and_delegate_to_human():
    orch, db = _make_orchestrator()
    sid = "sess_strikes"

    r1 = await orch.handle(
        ChatRequest(
            session_id=sid,
            message="No me sirve eso, ¿dónde puedo pagar la tarjeta?",
        )
    )
    assert r1.security.frustration_strikes == 1
    assert r1.router.intent == "payment_methods"

    r2 = await orch.handle(
        ChatRequest(
            session_id=sid,
            message="Otra vez lo mismo, no entendés lo que te pregunto",
        )
    )
    assert r2.router.intent == "human_handoff"
    assert r2.execution_path == "human_escalation"
    assert r2.security.frustration_strikes >= 2
    ticket = db.fetch_one("SELECT * FROM tickets WHERE session_id = 'sess_strikes'")
    assert ticket is not None and ticket["severity"] == "P2"


@pytest.mark.anyio
async def test_unanswerable_rag_policy_question_auto_escalates_to_human_without_hallucinating():
    orch, db = _make_orchestrator()
    res = await orch.handle(
        ChatRequest(
            session_id="sess_rag_miss",
            message="¿Qué términos y condiciones tienen para préstamos hipotecarios a 25 años?",
        )
    )
    assert res.citations == []
    assert res.execution_path == "human_escalation"
    assert res.structured_artifact is not None
    assert res.structured_artifact["reason"] == "rag_unanswerable_handoff"
    ticket = db.fetch_one("SELECT * FROM tickets WHERE session_id = 'sess_rag_miss'")
    assert ticket is not None


@pytest.mark.anyio
async def test_gemini_decision_1_semantic_frustration_triggers_human_handoff():
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode())
        assert "customer_frustration" in body["questions"]
        return httpx.Response(
            200,
            json={
                "answers": {
                    "is_prompt_injection": {"type": "noul", "noul": 0.02, "confidence": 0.98},
                    "customer_frustration": {"type": "noul", "noul": 0.91, "confidence": 0.91},
                    "intent": {
                        "type": "choice",
                        "choice": "policy_and_terms_rag",
                        "confidence": 0.65,
                        "probabilities": {"policy_and_terms_rag": 0.65},
                    },
                }
            },
        )

    settings = Settings(
        db_path=":memory:",
        gemini_api_keys="synth-frust-key",
        litellm_router_model="gemini-decision-1",
    )
    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        client = LiteLLMClient(settings=settings, http_client=http_client)
        orch, db = _make_orchestrator(settings=settings, litellm_client=client)
        # Subtle frustration without explicit curse keywords -> caught by semantic Decision 1 score
        res = await orch.handle(
            ChatRequest(
                session_id="sess_sem_frust",
                message=(
                    "Es la tercera vez esta semana que escribo por este tema y sigo "
                    "esperando una respuesta coherente de parte de ustedes"
                ),
            )
        )

    assert res.router.intent == "human_handoff"
    assert res.execution_path == "human_escalation"
    assert res.security.frustration_level == "high"
    assert db.fetch_one("SELECT * FROM tickets WHERE session_id = 'sess_sem_frust'") is not None
