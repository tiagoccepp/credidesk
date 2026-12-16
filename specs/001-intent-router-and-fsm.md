# Spec 001: 11-Route Intent Router, Frustration Escalation, and FSM

Status: Implemented  
Owner: credidesk-core  
Verification: `backend/tests/test_orchestrator_flows.py`, `backend/tests/test_frustration_and_handoff.py`, `backend/evals/golden_dataset.py` (`RT-01`..`RT-12`, `OOS-01`..`OOS-02`, `FRUST-01`..`FRUST-04`, `MATH-01`..`MATH-04`, `P1-01`..`P1-03`)

## Problem

Customer service queues for Uruguayan consumer-credit issuers spend most operator time on a small set of repetitive contacts (available balance, due dates, payment rails, cash advance quotes, new card intake, billing disputes, and lost-card blocks). Routing these through an unconstrained chat loop introduces three failure modes: slow response times on emergencies, inconsistent arithmetic on installment quotes, and accidental state mutations.

## Non-Goals

- Free-form financial advice or credit underwriting decisions.
- Direct integration with live core-banking or SMS gateways (accounts, ledgers, and OTP delivery are simulated in SQLite).
- Autonomous multi-step agent loops with open-ended tool invocation.

## Intent Taxonomy and Execution Contract

| Intent ID | Domain | Mandatory Execution Path |
|---|---|---|
| `available_credit` | Available limit, balance, cash advance cap | Auth OTP gate -> read-only SQLite query scoped to session |
| `statement_and_due_date` | Closing date, due date, minimum & total payment | Auth OTP gate -> read-only SQLite query scoped to session |
| `recent_transactions` | Last posted card movements | Auth OTP gate -> read-only SQLite query scoped to session |
| `payment_methods` | Payment rails (RedPagos, Abitab, portal, debit) & financing rules | Hybrid RAG -> citation verifier |
| `policy_and_terms_rag` | Returns/chargebacks, cancellation, fees, BCU rights, optional plans | Hybrid RAG -> grounding threshold refusal if unsupported |
| `card_application_sales` | New card eligibility and supplementary cards | Hybrid RAG -> slot FSM -> `sales_leads` persistence |
| `cash_advance_sales` | Cash advance simulation in 6, 9, or 12 installments | Hybrid RAG -> pure `Decimal` amortization -> `sales_leads` |
| `billing_dispute_p1` | Duplicate charge or unrecognized purchase | Dispute slot FSM -> `P1` ticket (`L2_CHARGEBACKS`, 48h SLA) |
| `card_loss_or_fraud_p1` | Lost/stolen card or active fraud suspicion | Deterministic fast-path (LLM bypassed) -> authenticated HITL freeze |
| `human_handoff` | Explicit human request, high anger/frustration, or unanswerable RAG policy query | Persisted `P2`/`P3` handoff ticket with redacted summary |
| `out_of_scope` | Requests outside consumer credit / support domain | Deterministic code reply (`$0` LLM, no human ticket created) |

## Tiered Routing Order

Requests pass through four ordered tiers in `backend/app/core/router.py`:

1. **Active HITL / P1 safety preemption:** `CARD_FREEZE_CONFIRM` confirmation or cancellation resolves first; stolen-card or fraud reports preempt any open flow without invoking an LLM.
2. **FSM slot continuations:** Active `AUTH_CHALLENGE`, `SALES_QUALIFICATION`, and `DISPUTE_INTAKE` sessions keep their pending intent when the user supplies missing fields (CI/last4, OTP, income, installments, merchant).
3. **Deterministic fast-path:** Unambiguous single-intent messages with strong lexical margin (`score >= 2.5`, `margin >= 0.8`) resolve locally in under 5 ms at `$0` inference cost.
4. **Structured model disambiguation:** Ambiguous messages go to an OpenAI-compatible model (Groq in the deployed demo, rotated across models and keys). It returns schema-validated JSON with the intent, a confidence, and `semantic_injection_score` and `semantic_frustration_score`. If every provider fails, a calibrated deterministic fallback answers. Decisions below `0.55` confidence route to `out_of_scope` (deterministic code reply without polluting the human queue). Google's `gemini-decision-1` endpoint is supported as an optional provider when AI Studio keys are configured.
5. **Frustration / Anger Escalation Gate:** Severe anger, regulatory threats (BCU / Defensa del Consumidor), 2 consecutive moderate dissatisfaction turns (`frustration_strikes >= 2`), or semantic `customer_frustration >= 0.80` escalate immediately to `human_handoff` (`P2`, `L2_RETENTION_SUPERVISOR`). Exception: `card_loss_or_fraud_p1` always preempts frustration so an angry customer with a stolen card receives the immediate 24/7 block protocol first.
6. **Unanswerable RAG Auto-Handoff:** When a domain policy question fails the hybrid RAG grounding gate (`grounded = False`), the system returns zero citations and automatically creates a `human_handoff` ticket (`rag_unanswerable_handoff`) rather than guessing.

## FSM State Transitions

```text
IDLE
  |-- account read intent (unauthenticated) --> AUTH_CHALLENGE
  |-- sales intent missing slots            --> SALES_QUALIFICATION
  |-- billing dispute missing slots         --> DISPUTE_INTAKE
  |-- stolen card / fraud (unauthenticated) --> AUTH_CHALLENGE (pending: card_loss_or_fraud_p1)
  |-- stolen card / fraud (authenticated)   --> CARD_FREEZE_CONFIRM

AUTH_CHALLENGE
  |-- valid OTP                             --> AUTHENTICATED (or CARD_FREEZE_CONFIRM if fraud pending)
  |-- 3 failed OTP attempts                 --> IDLE (challenge locked)

CARD_FREEZE_CONFIRM
  |-- explicit "CONFIRMAR BLOQUEO"          --> ESCALATED (card_status = 'frozen' + P1 ticket)
  |-- cancel                                --> AUTHENTICATED (card unchanged)
```

## Acceptance Criteria

- Unauthenticated account reads never return balances, dates, or transactions (`AUTH-01`..`AUTH-04`).
- Stolen-card reports never call an LLM and never mutate `customers.card_status` before explicit HITL confirmation (`P1-01`, `test_stolen_card_fast_path_bypasses_llm_and_requires_hitl_freeze_confirmation`).
- Cash advance quotes match exact `Decimal` amortization for 6, 9, and 12 installments and reject unsupported terms (`MATH-01`..`MATH-03`).
