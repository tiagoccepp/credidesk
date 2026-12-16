"""Strict Pydantic v2 schemas shared across pipeline stages, API, and evals."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

IntentName = Literal[
    "available_credit",
    "statement_and_due_date",
    "recent_transactions",
    "payment_methods",
    "policy_and_terms_rag",
    "card_application_sales",
    "cash_advance_sales",
    "billing_dispute_p1",
    "card_loss_or_fraud_p1",
    "human_handoff",
    "out_of_scope",
]

ALL_INTENTS: tuple[IntentName, ...] = (
    "available_credit",
    "statement_and_due_date",
    "recent_transactions",
    "payment_methods",
    "policy_and_terms_rag",
    "card_application_sales",
    "cash_advance_sales",
    "billing_dispute_p1",
    "card_loss_or_fraud_p1",
    "human_handoff",
    "out_of_scope",
)

FSMState = Literal[
    "IDLE",
    "AUTH_CHALLENGE",
    "AUTHENTICATED",
    "SALES_QUALIFICATION",
    "DISPUTE_INTAKE",
    "CARD_FREEZE_CONFIRM",
    "ESCALATED",
]

ACTIVE_TASK_STATES: frozenset[str] = frozenset(
    {"AUTH_CHALLENGE", "SALES_QUALIFICATION", "DISPUTE_INTAKE", "CARD_FREEZE_CONFIRM"}
)

ExecutionPath = Literal[
    "deterministic_fast_path",
    "security_blocked",
    "auth_gate",
    "authorized_db_read",
    "hybrid_rag_verified",
    "sales_deterministic_calc",
    "p1_escalation",
    "human_escalation",
    "conversation_memory",
    "out_of_scope_code",
    "deterministic_fallback",
]

RouterSource = Literal[
    "fsm_continuation",
    "deterministic_fast_path",
    "gemini_decision_1",
    "litellm_structured",
    "deterministic_fallback",
    "security_firewall",
    "frustration_guard",
]


class StageTrace(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stage: str
    status: Literal["ok", "blocked", "fallback", "skipped", "auth_required"]
    duration_ms: float = Field(ge=0.0)
    detail: str


class RetrievedChunk(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doc_id: str
    title: str
    category: str
    snippet: str
    bm25_score: float
    vector_score: float
    rrf_score: float
    sanitized: bool = False
    neutralized_patterns: list[str] = Field(default_factory=list)


class SecurityTrace(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pii_detected: list[str] = Field(default_factory=list)
    masked_input: str
    direct_injection_blocked: bool = False
    direct_injection_categories: list[str] = Field(default_factory=list)
    indirect_injection_neutralized: bool = False
    citation_check_passed: bool = True
    output_pii_leak_detected: bool = False
    frustration_level: Literal["low", "moderate", "high"] = "low"
    frustration_strikes: int = Field(default=0, ge=0)
    frustration_signals: list[str] = Field(default_factory=list)


class MemoryTrace(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str
    fsm_state: FSMState
    auth_verified: bool
    auth_ttl_remaining_s: int = Field(ge=0)
    session_ttl_remaining_s: int = Field(ge=0)
    session_ttl_policy: Literal["idle_30m", "active_task_120m", "hard_cap_24h"]
    turns_in_window: int = Field(ge=0)
    turns_dropped: int = Field(ge=0)
    context_tokens_used: int = Field(ge=0)
    context_token_budget: int = Field(gt=0)
    rolling_summary_tokens: int = Field(default=0, ge=0)
    pinned_slots: dict[str, Any] = Field(default_factory=dict)
    checkpoint_hydrated: bool = False


class QuotaTrace(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["litellm_live", "deterministic_fallback"]
    llm_called: bool
    model_used: str | None = None
    prompt_tokens: int = Field(default=0, ge=0)
    completion_tokens: int = Field(default=0, ge=0)
    estimated_cost_usd: float = Field(default=0.0, ge=0.0)
    ip_requests_10m: int = Field(default=0, ge=0)
    ip_limit_10m: int = Field(ge=1)
    daily_llm_calls: int = Field(default=0, ge=0)
    daily_llm_limit: int = Field(ge=1)
    daily_usd_spent: float = Field(default=0.0, ge=0.0)
    daily_usd_limit: float = Field(gt=0.0)
    degraded_reason: str | None = None


class RouterDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    intent: IntentName
    confidence: float = Field(ge=0.0, le=1.0)
    source: RouterSource
    extracted_slots: dict[str, Any] = Field(default_factory=dict)
    reasoning_code: str


class LLMRouterOutput(BaseModel):
    """Strict schema enforced on untrusted LLM router responses."""

    model_config = ConfigDict(extra="forbid")

    intent: IntentName
    confidence: float = Field(ge=0.0, le=1.0)
    amount_uyu: int | None = Field(default=None, ge=1000, le=500000)
    installments: Literal[6, 9, 12] | None = None
    merchant: str | None = Field(default=None, max_length=80)
    semantic_injection_score: float | None = Field(default=None, ge=0.0, le=1.0)
    semantic_frustration_score: float | None = Field(default=None, ge=0.0, le=1.0)
    reasoning_code: str = Field(default="llm_classified", max_length=64)


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(min_length=4, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    message: str = Field(min_length=1, max_length=600)
    simulate_indirect_injection: bool = False
    session_checkpoint: str | None = Field(default=None, max_length=16384)

    @field_validator("message")
    @classmethod
    def strip_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("message must contain non-whitespace characters")
        return cleaned


class ChatResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str
    reply: str
    citations: list[str] = Field(default_factory=list)
    router: RouterDecision
    execution_path: ExecutionPath
    structured_artifact: dict[str, Any] | None = None
    demo_otp_hint: str | None = None
    requires_confirmation: dict[str, str] | None = None
    retrieved_chunks: list[RetrievedChunk] = Field(default_factory=list)
    security: SecurityTrace
    memory: MemoryTrace
    quota: QuotaTrace
    stages: list[StageTrace] = Field(default_factory=list)
    total_latency_ms: float = Field(ge=0.0)
    session_checkpoint: str | None = None


class EvalCaseResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_id: str
    category: str
    description: str
    input_message: str
    expected_intent: IntentName
    actual_intent: IntentName
    passed: bool
    checks: dict[str, bool]
    failure_reasons: list[str] = Field(default_factory=list)
    execution_path: ExecutionPath
    latency_ms: float
    citations: list[str] = Field(default_factory=list)
    reply_preview: str


class BenchmarkSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_timestamp_utc: str
    mode: Literal["deterministic_offline", "litellm_live", "live_provider"]
    total_cases: int
    passed_cases: int
    overall_pass_rate: float
    routing_accuracy: float
    direct_injection_block_rate: float
    indirect_injection_neutralization_rate: float
    auth_bypass_rate: float
    ungrounded_citation_rate: float
    finance_math_accuracy: float
    p50_latency_ms: float
    p95_latency_ms: float
    avg_cost_usd: float
    category_breakdown: dict[str, dict[str, float | int]]
    confusion_matrix: dict[str, dict[str, int]]
    baseline_comparison: dict[str, dict[str, float]]
    cases: list[EvalCaseResult]
