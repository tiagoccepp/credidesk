# Spec 002: Security, Memory TTL, and Quota Invariants

Status: Implemented  
Owner: credidesk-core  
Verification: `backend/tests/test_pii_and_firewall.py`, `backend/tests/test_auth_and_memory.py`, `backend/tests/test_budget_and_litellm.py`, `backend/tests/test_rag_and_finance.py`, `backend/tests/test_secrets_hygiene.py`

## Problem

Deploying a public-facing financial support demo introduces four concrete risks: credential/quota exhaustion on the backing LLM keys, direct or indirect prompt injection, PII persistence in logs or model context, and stale authorization surviving beyond an active user session.

## Security Invariants

1. **Zero LLM tool privilege:** The LLM never receives SQL connections, customer IDs, or executable tool definitions. Every account read derives `customer_id` strictly from `sessions.verified_customer_id` in SQLite.
2. **PII redaction boundary (`backend/app/security/pii.py`):** Luhn-valid PANs (13-19 digits), Uruguayan C.I. formats (`X.XXX.XXX-X`, `XXXXXXX-X`, labeled 7-8 digits), labeled CVVs, email addresses, and Uruguayan mobile numbers are redacted before entering persisted session turns, security logs, or LLM requests.
3. **Direct prompt injection firewall (`backend/app/security/firewall.py`):** Inbound text is stripped of zero-width/bidi control characters, NFKC-normalized, inspected for Base64-encoded attack payloads, and checked across five deterministic categories (`role_override`, `system_exfiltration`, `delimiter_breakout`, `auth_bypass_claim`, `tool_hijacking`). Blocked requests short-circuit with `llm_called = false` and write an audit row to `security_events`.
4. **Indirect prompt injection sanitizer (`backend/app/core/rag.py`):** Every retrieved document chunk passes through `sanitize_retrieved_text` before prompt construction, removing HTML comment directives, tagged system blocks, and inline override/exfiltration sentences. Remaining text is isolated inside `<reference_doc>` tags.
5. **Post-generation verification (`backend/app/core/verifier.py`):** Outbound text is rejected and replaced with a verified deterministic fallback if it contains fabricated `[DOC-ID]` citations not present in retrieved chunks, prompt-template fragments, or unmasked PAN/CI/CVV data.
6. **Authentication hardening (`backend/app/security/auth.py`):** OTP codes are generated with `secrets.randbelow`, stored only as salted SHA-256 hashes, verified with `hmac.compare_digest`, expire after 300 seconds, and lock permanently after 3 failed attempts.

## Memory and Context Window Contract

Implemented in `backend/app/core/memory.py`:

| Parameter | Value | Rule |
|---|---|---|
| `SESSION_IDLE_TTL_SECONDS` | `1800` (30m) | Sliding inactivity expiry for `IDLE` and `AUTHENTICATED` sessions |
| `SESSION_ACTIVE_TASK_TTL_SECONDS` | `7200` (120m) | Extended inactivity expiry while FSM is in an open multi-step workflow |
| `AUTH_TTL_SECONDS` | `600` (10m) | Hard expiry for `verified_customer_id`, evaluated independently of chat activity |
| `SESSION_MAX_LIFETIME_SECONDS` | `86400` (24h) | Absolute session cap; forces deterministic purge of session and challenges |
| `CONTEXT_TOKEN_BUDGET` | `1200` tokens | Pins compact `working_state` first, keeps at most 6 recent PII-redacted turns, drops older turns and prior raw RAG chunks |

## Quota and Abuse Protection Contract

Implemented in `backend/app/core/budget.py` and `backend/app/core/litellm_client.py`:

- Client IPs are hashed before persistence (`ip_rate_events`) and bounded at 12 requests per 10 minutes and 40 requests per 24 hours. `X-Forwarded-For` is trusted only when `TRUST_PROXY=true` or `VERCEL=1`.
- Global daily LLM calls (`150`) and spend (`$0.50`) are tracked in SQLite (`daily_llm_usage`).
- Provider keys (`GROQ_API_KEYS`, `GEMINI_API_KEYS` or `LITELLM_API_KEYS`) and models rotate with automatic failover on HTTP `400`, `404`, `429` and `5xx` (capped at 3 attempts per request, `8s` timeout).
- Exceeding any limit degrades cleanly to `deterministic_fallback` without exposing HTTP 429/500 errors to the user.

## Acceptance Criteria

- Direct injection block rate = `100%` (`DINJ-01`..`DINJ-06`).
- Indirect injection neutralization rate = `100%` (`IINJ-01`..`IINJ-04`).
- Auth expiry revokes `require_verified_account` after 600s while keeping the conversational session alive (`test_otp_auth_flow_lockout_and_strict_10m_expiry`).
- Repository static secret scan reports 0 findings (`scripts/check_secrets.py`).
