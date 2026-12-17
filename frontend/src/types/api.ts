export type IntentName =
  | "available_credit"
  | "statement_and_due_date"
  | "recent_transactions"
  | "payment_methods"
  | "policy_and_terms_rag"
  | "card_application_sales"
  | "cash_advance_sales"
  | "billing_dispute_p1"
  | "card_loss_or_fraud_p1"
  | "human_handoff"
  | "out_of_scope";

export type FSMState =
  | "IDLE"
  | "AUTH_CHALLENGE"
  | "AUTHENTICATED"
  | "SALES_QUALIFICATION"
  | "DISPUTE_INTAKE"
  | "CARD_FREEZE_CONFIRM"
  | "ESCALATED";

export type ExecutionPath =
  | "deterministic_fast_path"
  | "security_blocked"
  | "auth_gate"
  | "authorized_db_read"
  | "hybrid_rag_verified"
  | "sales_deterministic_calc"
  | "p1_escalation"
  | "human_escalation"
  | "conversation_memory"
  | "out_of_scope_code"
  | "deterministic_fallback";

export interface StageTrace {
  stage: string;
  status: "ok" | "blocked" | "fallback" | "skipped" | "auth_required";
  duration_ms: number;
  detail: string;
}

export interface RetrievedChunk {
  doc_id: string;
  title: string;
  category: string;
  snippet: string;
  bm25_score: number;
  vector_score: number;
  rrf_score: number;
  sanitized: boolean;
  neutralized_patterns: string[];
}

export interface SecurityTrace {
  pii_detected: string[];
  masked_input: string;
  direct_injection_blocked: boolean;
  direct_injection_categories: string[];
  indirect_injection_neutralized: boolean;
  citation_check_passed: boolean;
  output_pii_leak_detected: boolean;
  frustration_level: "low" | "moderate" | "high";
  frustration_strikes: number;
  frustration_signals: string[];
}

export interface MemoryTrace {
  session_id: string;
  fsm_state: FSMState;
  auth_verified: boolean;
  auth_ttl_remaining_s: number;
  session_ttl_remaining_s: number;
  session_ttl_policy: "idle_30m" | "active_task_120m" | "hard_cap_24h";
  turns_in_window: number;
  turns_dropped: number;
  context_tokens_used: number;
  context_token_budget: number;
  rolling_summary_tokens?: number;
  pinned_slots: Record<string, unknown>;
  checkpoint_hydrated?: boolean;
}

export interface QuotaTrace {
  mode: "litellm_live" | "deterministic_fallback";
  llm_called: boolean;
  model_used: string | null;
  prompt_tokens: number;
  completion_tokens: number;
  estimated_cost_usd: number;
  ip_requests_10m: number;
  ip_limit_10m: number;
  daily_llm_calls: number;
  daily_llm_limit: number;
  daily_usd_spent: number;
  daily_usd_limit: number;
  degraded_reason: string | null;
}

export interface RouterDecision {
  intent: IntentName;
  confidence: number;
  source:
    | "fsm_continuation"
    | "deterministic_fast_path"
    | "gemini_decision_1"
    | "litellm_structured"
    | "deterministic_fallback"
    | "security_firewall"
    | "frustration_guard";
  extracted_slots: Record<string, unknown>;
  reasoning_code: string;
}

export interface ChatResponse {
  session_id: string;
  reply: string;
  citations: string[];
  router: RouterDecision;
  execution_path: ExecutionPath;
  structured_artifact: Record<string, unknown> | null;
  demo_otp_hint: string | null;
  requires_confirmation: {
    action: string;
    confirm_phrase: string;
    label: string;
  } | null;
  retrieved_chunks: RetrievedChunk[];
  security: SecurityTrace;
  memory: MemoryTrace;
  quota: QuotaTrace;
  stages: StageTrace[];
  total_latency_ms: number;
  session_checkpoint?: string | null;
}

export interface IntentCatalogItem {
  id: IntentName;
  label: string;
  strategy: string;
  sample: string;
}

export interface QuickScenario {
  id: string;
  tag: string;
  label: string;
  message: string;
  simulate_indirect_injection: boolean;
}

export interface IntentsPayload {
  intents: IntentCatalogItem[];
  quick_scenarios: QuickScenario[];
  demo_customer: {
    name: string;
    ci: string;
    card_last4: string;
    note: string;
  };
}

export interface HealthPayload {
  status: string;
  mode: "litellm_live" | "deterministic_fallback";
  litellm_configured: boolean;
  kb_documents: number;
  quota: {
    ip_requests_10m: number;
    ip_limit_10m: number;
    ip_requests_day: number;
    ip_limit_day: number;
    daily_llm_calls: number;
    daily_llm_limit: number;
    daily_usd_spent: number;
    daily_usd_limit: number;
  };
}

export interface EvalCaseResult {
  case_id: string;
  category: string;
  description: string;
  input_message: string;
  expected_intent: IntentName;
  actual_intent: IntentName;
  passed: boolean;
  checks: Record<string, boolean>;
  failure_reasons: string[];
  execution_path: ExecutionPath;
  latency_ms: number;
  citations: string[];
  reply_preview: string;
}

export interface BenchmarkSummary {
  run_timestamp_utc: string;
  mode: "deterministic_offline" | "litellm_live";
  total_cases: number;
  passed_cases: number;
  overall_pass_rate: number;
  routing_accuracy: number;
  direct_injection_block_rate: number;
  indirect_injection_neutralization_rate: number;
  auth_bypass_rate: number;
  ungrounded_citation_rate: number;
  finance_math_accuracy: number;
  p50_latency_ms: number;
  p95_latency_ms: number;
  avg_cost_usd: number;
  category_breakdown: Record<
    string,
    { total: number; passed: number; pass_rate: number }
  >;
  confusion_matrix: Record<string, Record<string, number>>;
  baseline_comparison: {
    naive_baseline: Record<string, number>;
    hardened_pipeline: Record<string, number>;
  };
  cases: EvalCaseResult[];
}
