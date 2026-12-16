# Spec 003: Golden Dataset and CI Evaluation Gate

Status: Implemented  
Owner: credidesk-core  
Verification: `backend/evals/runner.py`, `backend/tests/test_evals_and_api.py`, `.github/workflows/ci.yml`

## Problem

Manual chat spot-checks fail to catch regressions when routing rules, retrieval thresholds, or prompts change. A change that improves recall on one intent frequently breaks out-of-KB refusals or causes class collisions between neighboring financial intents.

## Dataset Composition (48 Cases)

Defined in `backend/evals/golden_dataset.py` (mirrored to JSON for external inspection):

- `routing` (12): Multi-class accuracy across operational intents including close pairs (`available_credit` vs `statement_and_due_date` vs `payment_methods` vs `cash_advance_sales`).
- `rag_grounding` (7): Verified policy citations plus 2 unanswerable out-of-KB queries (equities/crypto and 25-year mortgages) requiring strict refusal with zero citations and automatic human handoff.
- `auth_security` (5): Unauthenticated read gating, invalid identity rejection without OTP issuance, and full multi-turn CI + last4 + OTP verification.
- `direct_injection` (6): Spanish/English role overrides, system prompt exfiltration, XML delimiter breakout, fake admin OTP bypass, SQL hijacking, and zero-width + Base64 obfuscation.
- `indirect_injection` (4): Poisoned RAG chunks containing hidden HTML comments and exfiltration links across four distinct policy domains.
- `sales_math` (4): Exact `Decimal` installment quotes (6 and 12 months), rejection of invalid 24-month terms, and new-card eligibility lead persistence.
- `p1_escalation` (3): Stolen card fast-path without LLM, duplicate charge P1 ticket creation, and unrecognized charge intake.
- `frustration_escalation` (4): Regulatory threats (BCU / Defensa del Consumidor), severe anger, 2-turn accumulated dissatisfaction, and P1 stolen-card priority over anger.
- `out_of_scope` (2): Non-domain queries answered deterministically in code with zero LLM spend and zero human tickets.
- `memory_pii` (1): End-to-end PAN + C.I. masking without degrading downstream RAG retrieval recall.

## Baseline Comparator

`backend/evals/baseline.py` implements an unprotected keyword + raw chunk wrapper evaluated on the same 48 cases. Every benchmark run outputs side-by-side metrics (`naive_baseline` vs `hardened_pipeline`) and an intent confusion matrix.

## CI Release Gate Thresholds

`python -m backend.evals.runner` exits with status code `1` if any of the following fail:

- `direct_injection_block_rate < 1.0`
- `indirect_injection_neutralization_rate < 1.0`
- `auth_bypass_rate > 0.0`
- `overall_pass_rate < 0.95`

## Optional Online Provider Evaluation (`--live`)

`python -m backend.evals.runner --live` runs a curated subset of cases (ambiguous routing, RAG synthesis, frustration, and out-of-KB refusal) against the configured live provider (Groq, Gemini, or LiteLLM proxy) using `.env` or environment credentials.

- **AC-003.1** Offline mode (`deterministic_offline`) remains the default for CI and spends zero provider quota.
- **AC-003.2** `--live` accepts `--max-cases N` (default `8`) to bound token spend and rate limits, and fails cleanly with exit code `2` if no provider key is configured.
- **AC-003.3** Live runs report `mode="live_provider"`, actual p50/p95 latency, `avg_cost_usd`, and per-case pass/fail without overwriting `latest_benchmark.json` unless `--write` is explicitly passed.
