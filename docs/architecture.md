# Architecture Notes

## Guiding Constraints

1. **Deterministic envelope around probabilistic calls:** The model only classifies ambiguous queries (strict Pydantic schema `LLMRouterOutput`) or drafts concise prose over pre-verified `<reference_doc>` blocks. It never receives database credentials, customer IDs, or executable tool bindings.
2. **Low latency via tiered routing:** Unambiguous high-frequency requests and all P1 stolen-card reports resolve on the deterministic path in under 5 ms with `$0` inference cost. Ambiguous language falls through to the model router only when budget and IP limits allow.
3. **Predictable memory lifecycle:** Conversational continuity and financial authorization do not share the same lifetime.

## Dual-TTL Memory Policy

Implemented in `backend/app/core/memory.py`:

- **Idle session TTL (`30 min`):** Standard sliding inactivity timeout for `IDLE` and `AUTHENTICATED` sessions.
- **Active-task extension (`120 min`):** While the FSM is inside an open multi-step workflow (`AUTH_CHALLENGE`, `SALES_QUALIFICATION`, `DISPUTE_INTAKE`, `CARD_FREEZE_CONFIRM`), inactivity tolerance extends to 2 hours so users collecting receipts or verifying amounts are not dropped mid-flow.
- **Auth verification TTL (`10 min`):** `auth_expires_at` is checked independently on every read. A session can remain conversationally alive after 10 minutes while automatically revoking `account:read` access.
- **Hard lifetime cap (`24 h`):** Regardless of ongoing activity, sessions are purged deterministically once `now - created_at >= 86400s`.
- **Context window budget (`1200 tokens`):** `ContextAssembler` pins structured `working_state` (~80 tokens), keeps at most the 6 most recent PII-redacted turns within budget, and strips prior RAG chunks so old retrieval results cannot bloat tokens or carry indirect injections into future turns.

## Hybrid Retrieval & Grounding

Implemented in `backend/app/core/rag.py` and `backend/app/core/verifier.py`:

- **Lexical leg:** SQLite `FTS5` with `unicode61 remove_diacritics 2` and weighted BM25 over title, tags, and content.
- **Semantic/morphological leg:** Offline TF-IDF cosine similarity over word unigrams and character 4-grams (handles Rioplatense Spanish inflections without external embedding latency or API spend).
- **Fusion:** Reciprocal Rank Fusion (`k = 60`) with a minor category tie-breaker and strict dual gating (`combined_signal >= 0.22`, `vector_score >= 0.11`, and content-token coverage `>= 34%`).
- **Verification:** `verify_grounded_output` rejects fabricated `[DOC-...]` tags, prompt leaks, or outbound PII before returning to the client, falling back to the sanitized source excerpt.
