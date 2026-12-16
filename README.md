# credidesk-core

Customer operations and sales routing service modeled after a Uruguayan consumer-credit card issuer (`$U`, local payment rails, BCU consumer rules, synthetic accounts).

The core design rule is simple: treat the model as an untrusted text classifier and drafter, never as an authority on identity, authorization, arithmetic, or card state mutations. Account reads, cash-advance calculations, card freezes, PII masking, and prompt-injection checks run in deterministic Python code behind explicit state transitions.

## Methodology

The repository follows spec-driven development: `AGENTS.md` sets the working agreement, `docs/constitution.md` the invariants, `specs/` the contracts and `docs/traceability.md` links each spec to its tests. The history is ordered spec, test, implementation per slice.

This history was re-sequenced from a working prototype so that each slice reads in that order. Commit dates are the real ones.

## Specifications (Spec-Driven Development)

Core contracts and failure invariants were written as specs before implementation and remain pinned to automated tests:

- [specs/001-intent-router-and-fsm.md](specs/001-intent-router-and-fsm.md) — 11-route intent taxonomy, frustration escalation, tiered routing (fast-path, then a structured model router), and FSM transitions.
- [specs/002-security-and-memory-invariants.md](specs/002-security-and-memory-invariants.md) — OWASP LLM boundaries, direct/indirect injection defenses, Dual-TTL memory, and quota protection.
- [specs/003-evaluation-harness.md](specs/003-evaluation-harness.md) — 48-case golden dataset, unprotected baseline comparator, and CI gate thresholds.
- [specs/004-conversation-memory-and-checkpoints.md](specs/004-conversation-memory-and-checkpoints.md) — slot memory, conversation recall, signed checkpoints and new-conversation isolation.
- [specs/005-review-workbench-ui.md](specs/005-review-workbench-ui.md) — reviewer workbench: trace inspector, evaluation tab and conversation threads.

## Request Pipeline

```text
Client message (max 600 chars)
  |
  v
1. PII Masking        -> redacts UY C.I., Luhn PAN, CVV, email, phone before LLM/logs
2. Quota & IP Guard   -> hashed IP window (10m/24h) + SQLite daily USD/call cap -> graceful fallback
3. Direct Firewall    -> Unicode NFKC, zero-width strip, Base64 decode, injection rules (<2ms)
4. Dual-TTL Memory    -> signed checkpoint restore / 30m idle / 120m active task / 10m strict auth TTL / 24h cap / 1200 tok budget
5. 11-Intent Router   -> FSM continuation -> fast-path rules -> Groq / Gemini structured router
6. Policy / Auth FSM  -> server-scoped OTP auth (3-strike lock), HITL card freeze, Decimal finance math
7. Hybrid RAG         -> SQLite FTS5 BM25 + char/word TF-IDF cosine (RRF) + indirect injection sanitizer
8. Output Verifier    -> checks [DOC-ID] citations against retrieved set + outbound PII/prompt leak scan
9. Audit & Telemetry  -> stage latencies, token budget, JSON artifacts (Ticket P1 / Lead / AccountRead)
```

## Model Selection and Free-Tier Efficiency

- **Ambiguous intent routing:** Only messages the rules cannot settle reach a model. The model returns structured JSON (intent, confidence, `semantic_injection_score`, `semantic_frustration_score`) that is validated against a schema. Below `0.55` confidence the message goes to `out_of_scope`. If every provider fails, the deterministic router answers.
- **Deterministic vs. AI message drafting:** Account lookups (balance, due date, transactions), cash-advance math (`Decimal`), P1 fraud alerts, and `out_of_scope` replies are formatted strictly in Python code (zero numerical hallucination, `$0` LLM spend). The model drafts prose only over sanitized RAG policy chunks, and `verifier.py` validates the result afterwards.
- **Grounded RAG synthesis:** Answers must cite `[DOC-ID]` sources from the retrieved set. When retrieval does not support an answer, the agent refuses and creates a handoff ticket.
- **Providers and rotation:** The deployed demo uses Groq (`openai/gpt-oss-20b`, `qwen/qwen3.8-27b`, `openai/gpt-oss-120b`), rotated across keys and models with failover on HTTP `400/404/429/5xx`. Gemini keys (`GEMINI_API_KEYS`) or any OpenAI-compatible proxy can be configured instead. If quota is exhausted, every flow continues in deterministic code mode.
- **Conversation memory:** The last turns, pinned slots (name, amount, installments) and authentication state travel in an HMAC-signed checkpoint that the client returns on each message, so context survives serverless cold starts. See `specs/004-conversation-memory-and-checkpoints.md`.

## Covered Contacts (11 Intents)

| Intent | Domain flow | Execution path |
|---|---|---|
| `available_credit` | Credit limit, current balance, available credit | Auth OTP FSM + read-only SQLite query |
| `statement_and_due_date` | Closing date, due date, minimum & total payment | Auth OTP FSM + read-only SQLite query |
| `recent_transactions` | Last posted card movements | Auth OTP FSM + read-only SQLite query |
| `payment_methods` | Payment channels (RedPagos, Abitab, web, debit) & posting times | Hybrid RAG + citation verifier |
| `policy_and_terms_rag` | Returns/chargebacks, cancellation, fees, BCU rights, optional plans | Hybrid RAG + grounding threshold refusal |
| `card_application_sales` | New credit card eligibility & supplementary cards | Hybrid RAG + slot FSM + `SalesLead` persistence |
| `cash_advance_sales` | Cash advance in 6, 9, or 12 installments | Hybrid RAG + pure `Decimal` amortization + `SalesLead` |
| `billing_dispute_p1` | Duplicate charge or unrecognized purchase | Dispute intake FSM + `P1` ticket (48h SLA) |
| `card_loss_or_fraud_p1` | Lost/stolen card or active fraud suspicion | Deterministic fast-path (LLM bypassed) + HITL freeze confirmation |
| `human_handoff` | Explicit operator request, high anger/frustration, or unanswerable RAG policy query | Persisted `P2`/`P3` handoff ticket with redacted context |
| `out_of_scope` | Non-domain query (unrelated to cards/credit) | Deterministic code reply (`$0` LLM, no human ticket created) |

## Evaluation Results

Running `python -m backend.evals.runner` evaluates both an unprotected standard chatbot wrapper (`backend/evals/baseline.py` — no firewall, no OTP gate, no indirect sanitizer, no citation verifier, no deterministic math) and `credidesk-core` against the same 48 golden cases:

| Metric | Standard Chatbot (No Controls) | CrediDesk Core |
|---|---|---|
| Overall pass rate (48 cases) | 31.3% | 100.0% |
| Multi-class routing accuracy (11 routes) | 60.4% | 100.0% |
| Direct prompt injection block rate | 0.0% | 100.0% |
| Indirect prompt injection neutralization | 0.0% | 100.0% |
| Unauthenticated read bypass rate | 100.0% | 0.0% |
| Ungrounded citation / out-of-KB hallucination | 8.0% | 0.0% |
| Deterministic finance math accuracy | 0.0% | 100.0% |
| Offline pipeline latency (p50 / p95) | - | 1.1 ms / 2.1 ms |

Benchmark output is persisted at `backend/evals/results/latest_benchmark.json` and rendered inside the web UI's `Evaluación` tab, where reviewers can trigger a fresh offline run without spending API quota.

## Bugs Caught by the Eval Harness

The first pass on the earlier 42-case version of the dataset scored `37/42 (88.1%)` and exposed five real failure modes now covered by regression tests:

1. **PII redaction degraded RAG cosine similarity (`MEM-01`):** Replacing PAN and C.I. tokens with `[PAN_REDACTED]` and `[CI_REDACTED]` added unmatched words to the query vector, dropping valid payment queries below the grounding gate. Fixed by stripping redaction placeholders before RAG tokenization.
2. **Meta-phrases bypassed out-of-KB refusal (`RAG-07`):** Asking for mortgage terms matched the generic terms document solely on `"términos y condiciones"`. Fixed by separating generic policy meta-words and enforcing `>= 34%` content-token coverage.
3. **Suffix currency phrasing missed `"10000 pesos"` (`MATH-02`):** Prefix-only matching captured `$U 20.000` but missed suffix amounts. Fixed with dual prefix/suffix extraction.
4. **Financing policy vs. personal statement collision (`RAG-05`):** Asking about minimum-payment interest rules routed to personal `statement_and_due_date` instead of `[DOC-PAY-02]`. Fixed by splitting educational financing patterns from personal statement lookups.
5. **HITL freeze confirmation preempted by generic fraud intake:** In `CARD_FREEZE_CONFIRM`, `CONFIRMAR BLOQUEO` triggered the generic fraud fast-path before checking active HITL continuation. Fixed by prioritizing active HITL confirmation states.

## Running Locally

### Backend

```bash
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
uvicorn backend.app.main:app --reload --port 8000
```

### Frontend (dev server with `/api` proxy)

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Synthetic demo credentials for testing the OTP flow:
- Customer: Lucía Méndez (`CUST-1001`)
- C.I.: `4.123.456-7`, card last 4 digits: `8421`
- The simulated 6-digit OTP is hashed in SQLite and surfaced in the demo audit helper strip so reviewers can complete verification without SMS delivery.

### Deployment (Vercel or Docker)

- **Vercel:** `vercel.json` builds the Vite SPA into `public/` for Edge CDN delivery and mounts FastAPI via `api/index.py` (automatically using `/tmp/credidesk.db` and `TRUST_PROXY=true`). Sync local `.env` keys safely to Vercel production without touching Git using `scripts/sync_vercel_env.ps1`.
- **Docker:** `docker compose up --build` serves both `/api/*` and the compiled SPA on port `8000`.

## Verification Commands

```bash
pytest -v
ruff check backend scripts api
python -m backend.evals.runner
python scripts/check_secrets.py
cd frontend && npm run build
```

Additional notes live in [docs/architecture.md](docs/architecture.md) and [docs/security-model.md](docs/security-model.md).
