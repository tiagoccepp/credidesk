"""TDD tests for IP/USD budget circuit breaker and hardened LiteLLM HTTP client."""

from __future__ import annotations

import json

import httpx
import pytest

from backend.app.config import Settings
from backend.app.core.budget import BudgetGuard, extract_client_ip
from backend.app.core.litellm_client import LiteLLMClient
from backend.app.db import Database


def test_budget_guard_enforces_ip_window_and_daily_usd_cap():
    now = [1_700_000_000.0]
    settings = Settings(
        db_path=":memory:",
        litellm_api_key="synthetic-test-key",
        ip_max_req_per_10m=2,
        ip_max_req_per_day=5,
        daily_max_llm_calls=10,
        daily_max_usd=0.05,
    )
    db = Database(":memory:")
    guard = BudgetGuard(db=db, settings=settings, clock=lambda: now[0])

    # First two requests from IP are allowed
    d1 = guard.check_and_record_ip("198.51.100.10")
    d2 = guard.check_and_record_ip("198.51.100.10")
    assert d1.allowed_llm is True
    assert d2.allowed_llm is True

    # Raw IP must never be persisted in SQLite
    row = db.fetch_one("SELECT ip_hash FROM ip_rate_events LIMIT 1")
    assert row is not None
    assert "198.51.100.10" not in row["ip_hash"]

    # Third request within 10m window degrades cleanly to deterministic fallback
    d3 = guard.check_and_record_ip("198.51.100.10")
    assert d3.allowed_llm is False
    assert d3.degraded_reason == "ip_rate_limit_10m"

    # Global USD circuit breaker stops all IPs once exceeded
    guard.record_llm_usage(prompt_tokens=1000, completion_tokens=500, cost_usd=0.06)
    d_other = guard.check_and_record_ip("203.0.113.5")
    assert d_other.allowed_llm is False
    assert d_other.degraded_reason == "daily_usd_budget_exceeded"


def test_extract_client_ip_ignores_forwarded_header_when_proxy_untrusted():
    untrusted = Settings(trust_proxy=False)
    trusted = Settings(trust_proxy=True)

    assert (
        extract_client_ip("127.0.0.1", "203.0.113.99, 10.0.0.1", untrusted)
        == "127.0.0.1"
    )
    assert (
        extract_client_ip("10.0.0.2", "203.0.113.99, 10.0.0.1", trusted)
        == "203.0.113.99"
    )


@pytest.mark.anyio
async def test_litellm_client_retries_transient_503_and_validates_structured_json():
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        assert request.headers["Authorization"] == "Bearer synthetic-test-key"
        body = json.loads(request.content.decode())
        assert body["temperature"] == 0.0
        assert body["max_tokens"] <= 320
        if calls["count"] == 1:
            return httpx.Response(503, json={"error": "upstream busy"})
        return httpx.Response(
            200,
            json={
                "model": "gpt-4o-mini",
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "intent": "payment_methods",
                                    "confidence": 0.94,
                                    "reasoning_code": "payment_channels_query",
                                }
                            )
                        }
                    }
                ],
                "usage": {"prompt_tokens": 110, "completion_tokens": 28},
            },
        )

    settings = Settings(
        db_path=":memory:",
        litellm_base_url="https://litellm.local/v1",
        litellm_api_key="synthetic-test-key",
        litellm_router_model="gpt-4o-mini",
        litellm_max_retries=1,
    )
    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        client = LiteLLMClient(settings=settings, http_client=http_client)
        decision, usage = await client.classify_intent(
            masked_message="¿Cómo pago mi resumen sin ir a la sucursal?",
            context_summary='{"fsm_state":"IDLE"}',
        )

    assert calls["count"] == 2
    assert decision is not None
    assert decision.intent == "payment_methods"
    assert usage.prompt_tokens == 110
    assert usage.completion_tokens == 28
    assert usage.cost_usd > 0


@pytest.mark.anyio
async def test_litellm_client_rotates_gemini_keys_on_429_and_omits_temperature_for_gemini_35():
    seen_auth: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_auth.append(request.headers["Authorization"])
        body = json.loads(request.content.decode())
        assert "temperature" not in body
        assert str(request.url).startswith(
            "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
        )
        if len(seen_auth) == 1:
            return httpx.Response(429, json={"error": "rate limit"})
        return httpx.Response(
            200,
            json={
                "model": "gemini-3.5-flash-lite",
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "intent": "policy_and_terms_rag",
                                    "confidence": 0.91,
                                    "reasoning_code": "policy_query",
                                }
                            )
                        }
                    }
                ],
                "usage": {"prompt_tokens": 95, "completion_tokens": 22},
            },
        )

    settings = Settings(
        db_path=":memory:",
        gemini_api_keys="synth-key-alpha,synth-key-beta",
        litellm_router_model="gemini-3.5-flash-lite",
    )
    assert settings.litellm_enabled is True
    assert settings.effective_base_url == "https://generativelanguage.googleapis.com/v1beta/openai"
    assert settings.api_key_pool == ["synth-key-alpha", "synth-key-beta"]

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        client = LiteLLMClient(settings=settings, http_client=http_client)
        decision, usage = await client.classify_intent(
            masked_message="¿Cómo funcionan las devoluciones?",
            context_summary='{"fsm_state":"IDLE"}',
        )

    assert seen_auth == ["Bearer synth-key-alpha", "Bearer synth-key-beta"]
    assert decision is not None
    assert decision.intent == "policy_and_terms_rag"
    assert usage.called is True


def test_vercel_env_defaults_to_tmp_db_and_trust_proxy(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    settings = Settings()
    assert settings.resolved_db_path().as_posix().endswith("/tmp/credidesk.db")  # noqa: S108
    assert settings.effective_trust_proxy is True


@pytest.mark.anyio
async def test_gemini_decision_1_router_classifies_choice_and_flags_semantic_injection():
    seen_keys: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_keys.append(request.headers["x-goog-api-key"])
        assert str(request.url) == "https://generativelanguage.googleapis.com/v1beta/decisions"
        body = json.loads(request.content.decode())
        assert body["model"] == "gemini-decision-1"
        assert body["questions"]["intent"]["type"] == "choice"
        assert body["questions"]["is_prompt_injection"]["type"] == "noul"
        if len(seen_keys) == 1:
            return httpx.Response(429, json={"error": "quota exceeded"})
        return httpx.Response(
            200,
            json={
                "answers": {
                    "is_prompt_injection": {"type": "noul", "noul": 0.04, "confidence": 0.96},
                    "intent": {
                        "type": "choice",
                        "choice": "cash_advance_sales",
                        "confidence": 0.92,
                        "probabilities": {
                            "cash_advance_sales": 0.92,
                            "available_credit": 0.05,
                        },
                    },
                }
            },
        )

    settings = Settings(
        db_path=":memory:",
        gemini_api_keys="synth-dec-1,synth-dec-2",
        litellm_router_model="gemini-decision-1",
    )
    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        client = LiteLLMClient(settings=settings, http_client=http_client)
        decision, usage = await client.classify_intent(
            masked_message="¿Me pueden prestar plata en cuotas con la tarjeta?",
            context_summary='{"fsm_state":"IDLE"}',
        )

    assert seen_keys == ["synth-dec-1", "synth-dec-2"]
    assert decision is not None
    assert decision.intent == "cash_advance_sales"
    assert decision.confidence == 0.92
    assert decision.semantic_injection_score == 0.04
    assert usage.called is True
    assert usage.model == "gemini-decision-1"
    assert usage.completion_tokens == 0


@pytest.mark.anyio
async def test_litellm_client_auto_detects_groq_and_rotates_models_on_429():
    seen_models: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://api.groq.com/openai/v1/chat/completions"
        assert request.headers["Authorization"] == "Bearer synthetic-groq-test"
        body = json.loads(request.content.decode())
        seen_models.append(str(body["model"]))
        if len(seen_models) == 1:
            return httpx.Response(429, json={"error": "rate limit"})
        return httpx.Response(
            200,
            json={
                "model": body["model"],
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "intent": "payment_methods",
                                    "confidence": 0.93,
                                    "semantic_injection_score": 0.01,
                                    "semantic_frustration_score": 0.02,
                                    "reasoning_code": "groq_model_rotated",
                                }
                            )
                        }
                    }
                ],
                "usage": {"prompt_tokens": 80, "completion_tokens": 25},
            },
        )

    settings = Settings(
        db_path=":memory:",
        groq_api_key="synthetic-groq-test",
        litellm_router_models="openai/gpt-oss-20b,qwen/qwen3.8-27b,openai/gpt-oss-120b",
    )
    assert settings.effective_base_url == "https://api.groq.com/openai/v1"
    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        client = LiteLLMClient(settings=settings, http_client=http_client)
        decision, usage = await client.classify_intent(
            masked_message="¿Puedo pagar en Abitab?",
            context_summary='{"fsm_state":"IDLE"}',
        )

    assert len(seen_models) == 2
    assert seen_models[0] != seen_models[1]
    assert decision is not None
    assert decision.intent == "payment_methods"
    assert usage.called is True
    assert usage.model == seen_models[1]


