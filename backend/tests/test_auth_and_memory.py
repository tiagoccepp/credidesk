"""TDD tests for SQLite seed DB, OTP authentication/lockout, and Dual-TTL memory."""

from __future__ import annotations

import pytest

from backend.app.config import Settings
from backend.app.core.memory import MemoryManager
from backend.app.db import Database
from backend.app.security.auth import AuthService


def _make_settings() -> Settings:
    return Settings(
        db_path=":memory:",
        session_idle_ttl_seconds=1800,
        session_active_task_ttl_seconds=7200,
        session_max_lifetime_seconds=86400,
        auth_ttl_seconds=600,
        context_token_budget=350,
    )


def test_otp_auth_flow_lockout_and_strict_10m_expiry():
    now = [1_700_000_000.0]
    clock = lambda: now[0]  # noqa: E731
    settings = _make_settings()
    db = Database(":memory:")
    memory = MemoryManager(db=db, settings=settings, clock=clock)
    auth = AuthService(db=db, memory=memory, settings=settings, clock=clock)

    session = memory.get_or_create("sess_auth_1")
    challenge = auth.start_challenge(session.session_id, ci_raw="4.123.456-7", last4="8421")
    assert challenge.ok is True
    assert challenge.demo_otp is not None and len(challenge.demo_otp) == 6

    # Verify OTP is never stored in plaintext in SQLite
    row = db.conn.execute(
        "SELECT otp_hash FROM auth_challenges WHERE session_id = ?", (session.session_id,)
    ).fetchone()
    assert row is not None
    assert challenge.demo_otp not in row["otp_hash"]

    # Wrong OTP fails and tracks attempts
    bad1 = auth.verify_otp(session.session_id, "000000")
    assert bad1.verified is False
    assert bad1.locked is False

    # Valid OTP succeeds before lockout
    ok = auth.verify_otp(session.session_id, challenge.demo_otp)
    assert ok.verified is True
    assert ok.customer_id == "CUST-1001"

    # Authorized account read succeeds while within 10m auth TTL
    account = auth.require_verified_account(session.session_id)
    assert account["customer_id"] == "CUST-1001"
    assert account["available_credit_uyu"] > 0

    # After 11 minutes (660s), conversation session is still alive (idle TTL 30m)
    # but financial authorization MUST be expired.
    now[0] += 660
    with pytest.raises(PermissionError):
        auth.require_verified_account(session.session_id)
    still_alive = memory.get_or_create(session.session_id)
    assert still_alive.auth_verified is False


def test_otp_locks_out_after_three_failed_attempts():
    now = [1_700_000_000.0]
    settings = _make_settings()
    db = Database(":memory:")
    memory = MemoryManager(db=db, settings=settings, clock=lambda: now[0])
    auth = AuthService(db=db, memory=memory, settings=settings, clock=lambda: now[0])

    session = memory.get_or_create("sess_lockout")
    challenge = auth.start_challenge(session.session_id, ci_raw="4.123.456-7", last4="8421")
    assert challenge.demo_otp is not None

    for _ in range(3):
        res = auth.verify_otp(session.session_id, "999999")
    assert res.verified is False
    assert res.locked is True

    # Even the previously valid OTP must now be rejected
    after_lock = auth.verify_otp(session.session_id, challenge.demo_otp)
    assert after_lock.verified is False
    assert after_lock.locked is True


def test_dual_ttl_idle_vs_active_task_and_24h_hard_cap():
    now = [1_700_000_000.0]
    settings = _make_settings()
    db = Database(":memory:")
    memory = MemoryManager(db=db, settings=settings, clock=lambda: now[0])

    idle_s = memory.get_or_create("sess_idle")
    memory.append_turn(idle_s.session_id, "user", "Hola, consulta general")

    task_s = memory.get_or_create("sess_task")
    memory.update_state(
        task_s.session_id,
        fsm_state="SALES_QUALIFICATION",
        pinned_slots={"product": "cash_advance", "amount_uyu": 20000},
    )
    memory.append_turn(task_s.session_id, "user", "Quiero un adelanto de 20000 pesos")

    # Advance 40 minutes (>30m idle TTL, <120m active-task TTL)
    now[0] += 2400

    reloaded_idle = memory.get_or_create("sess_idle")
    assert len(reloaded_idle.turns) == 0  # purged on idle expiry

    reloaded_task = memory.get_or_create("sess_task")
    assert reloaded_task.fsm_state == "SALES_QUALIFICATION"
    assert reloaded_task.pinned_slots["amount_uyu"] == 20000

    # Keep touching session across 24h boundary -> MUST still purge at 24h hard cap
    for _ in range(25):
        now[0] += 3600
        s = memory.get_or_create("sess_task")
        if s.fsm_state == "IDLE":
            break
    final_task = memory.get_or_create("sess_task")
    assert final_task.fsm_state == "IDLE"
    assert final_task.pinned_slots == {}


def test_context_assembler_enforces_token_budget_and_preserves_pinned_slots():
    now = [1_700_000_000.0]
    settings = _make_settings()
    db = Database(":memory:")
    memory = MemoryManager(db=db, settings=settings, clock=lambda: now[0])

    sid = "sess_window"
    memory.get_or_create(sid)
    memory.update_state(
        sid,
        fsm_state="SALES_QUALIFICATION",
        pinned_slots={"product": "card_application", "income_uyu": 65000},
    )
    for i in range(12):
        memory.append_turn(
            sid,
            "user" if i % 2 == 0 else "assistant",
            f"Turno {i}: consulta extensa sobre condiciones, cuotas y vencimientos " * 3,
        )

    assembled = memory.assemble_context(sid)
    assert assembled.tokens_used <= settings.context_token_budget
    assert assembled.turns_dropped > 0
    assert assembled.turns_in_window <= 6
    assert assembled.pinned_slots["income_uyu"] == 65000


@pytest.mark.anyio
async def test_signed_checkpoint_survives_cold_serverless_db_and_rejects_tampering():
    from backend.app.core.orchestrator import ChatOrchestrator
    from backend.app.schemas import ChatRequest

    now = [1_700_000_000.0]
    settings = Settings(db_path=":memory:", session_signing_secret="unit-test-secret")

    # Container A: user introduces themselves, authenticates via OTP, checks balance
    db_a = Database(":memory:")
    orch_a = ChatOrchestrator(db=db_a, settings=settings, clock=lambda: now[0])

    r0 = await orch_a.handle(ChatRequest(session_id="sess_srv", message="Hola, me llamo Tiago"))
    assert "Tiago" in r0.reply
    assert r0.session_checkpoint is not None

    r1 = await orch_a.handle(
        ChatRequest(
            session_id="sess_srv",
            message="¿Cuánto crédito disponible tengo?",
            session_checkpoint=r0.session_checkpoint,
        )
    )
    r2 = await orch_a.handle(
        ChatRequest(
            session_id="sess_srv",
            message="CI 4.123.456-7 últimos 4: 8421",
            session_checkpoint=r1.session_checkpoint,
        )
    )
    assert r2.demo_otp_hint is not None

    # Simulate cold Vercel container switch mid-OTP verification!
    db_b = Database(":memory:")
    orch_b = ChatOrchestrator(db=db_b, settings=settings, clock=lambda: now[0])

    r3 = await orch_b.handle(
        ChatRequest(
            session_id="sess_srv",
            message=r2.demo_otp_hint,
            session_checkpoint=r2.session_checkpoint,
        )
    )
    assert r3.execution_path == "authorized_db_read"
    assert r3.memory.auth_verified is True
    assert r3.memory.checkpoint_hydrated is True
    assert r3.memory.pinned_slots.get("user_name") == "Tiago"

    # Container C: recall name & follow-up on cold DB using signed checkpoint
    db_c = Database(":memory:")
    orch_c = ChatOrchestrator(db=db_c, settings=settings, clock=lambda: now[0])
    r4 = await orch_c.handle(
        ChatRequest(
            session_id="sess_srv",
            message="¿Cómo me llamo y de qué estábamos hablando?",
            session_checkpoint=r3.session_checkpoint,
        )
    )
    assert r4.execution_path == "conversation_memory"
    assert "Tiago" in r4.reply
    assert r4.memory.turns_in_window >= 2

    # Tampered checkpoint must be strictly rejected on a fresh container
    tampered = (r3.session_checkpoint[:-4] + "dead") if r3.session_checkpoint else ""
    db_d = Database(":memory:")
    orch_d = ChatOrchestrator(db=db_d, settings=settings, clock=lambda: now[0])
    r_tamper = await orch_d.handle(
        ChatRequest(
            session_id="sess_srv",
            message="¿Cuánto crédito disponible tengo?",
            session_checkpoint=tampered,
        )
    )
    assert r_tamper.memory.auth_verified is False
    assert r_tamper.execution_path == "auth_gate"

    # Cross-session replay must also be rejected
    r_replay = await orch_d.handle(
        ChatRequest(
            session_id="sess_other",
            message="¿Cuánto crédito disponible tengo?",
            session_checkpoint=r3.session_checkpoint,
        )
    )
    assert r_replay.memory.auth_verified is False
    assert r_replay.execution_path == "auth_gate"


@pytest.mark.anyio
async def test_multiturn_sales_followup_and_new_conversation_isolation():
    from backend.app.core.orchestrator import ChatOrchestrator
    from backend.app.schemas import ChatRequest

    settings = Settings(db_path=":memory:", session_signing_secret="unit-test-secret")
    db = Database(":memory:")
    orch = ChatOrchestrator(db=db, settings=settings)

    t1 = await orch.handle(
        ChatRequest(
            session_id="conv_1",
            message="Quiero simular un adelanto de $U 20.000 en 12 cuotas",
        )
    )
    assert t1.execution_path == "sales_deterministic_calc"
    assert "$U 20.000" in t1.reply
    assert "12 cuotas" in t1.reply

    # Follow-up only mentions "6 cuotas" -> must inherit $U 20.000 from memory
    t2 = await orch.handle(
        ChatRequest(
            session_id="conv_1",
            message="¿Y en 6 cuotas?",
            session_checkpoint=t1.session_checkpoint,
        )
    )
    assert t2.router.intent == "cash_advance_sales"
    assert "$U 20.000" in t2.reply
    assert "6 cuotas" in t2.reply

    # New conversation has clean memory with zero carryover
    fresh = await orch.handle(
        ChatRequest(
            session_id="conv_2",
            message="¿De qué estábamos hablando?",
        )
    )
    assert fresh.execution_path == "conversation_memory"
    assert "Recién iniciamos" in fresh.reply
    assert fresh.memory.turns_in_window == 2  # only this user + assistant turn


def test_rolling_summary_compacts_evicted_turns_masks_pii_and_survives_checkpoint():
    now = [1_700_000_000.0]
    settings = Settings(
        db_path=":memory:",
        context_token_budget=320,
        session_signing_secret="unit-test-secret",
    )
    db_a = Database(":memory:")
    mem_a = MemoryManager(db=db_a, settings=settings, clock=lambda: now[0])

    sid = "sess_rolling"
    mem_a.get_or_create(sid)
    # Turn 0 has an early fact + raw PII that must be masked before compaction
    mem_a.append_turn(
        sid, "user", "Consulta inicial sobre devolución en Tienda Alfa CI 4.123.456-7"
    )
    mem_a.append_turn(sid, "assistant", "Te explico la política de devoluciones y contracargos.")
    # Push 22 more turns so early turns are evicted past the 20-turn storage cap and 6-turn window
    for i in range(22):
        role = "user" if i % 2 == 0 else "assistant"
        mem_a.append_turn(sid, role, f"Seguimiento {i}: consulta sobre cuotas y vencimientos.")

    assembled = mem_a.assemble_context(sid)
    assert assembled.tokens_used <= settings.context_token_budget
    assert assembled.turns_dropped > 0
    assert assembled.rolling_summary != ""
    assert "4.123.456-7" not in assembled.rolling_summary
    assert "Resumen previo" in assembled.rendered_summary

    trace = mem_a.build_trace(sid)
    assert trace.rolling_summary_tokens > 0
    assert trace.context_tokens_used <= settings.context_token_budget

    # Checkpoint must preserve the rolling summary across a cold serverless DB
    token = mem_a.export_checkpoint(sid)
    db_b = Database(":memory:")
    mem_b = MemoryManager(db=db_b, settings=settings, clock=lambda: now[0])
    assert mem_b.hydrate_from_checkpoint(sid, token) is True
    assembled_b = mem_b.assemble_context(sid)
    assert assembled_b.rolling_summary != ""
    assert assembled_b.tokens_used <= settings.context_token_budget
    assert "4.123.456-7" not in assembled_b.rolling_summary
