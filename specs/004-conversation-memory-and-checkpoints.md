# Spec 004: Conversation memory and signed checkpoints

Status: accepted
Decision record: `docs/adr/0003-signed-stateless-session-checkpoints.md`
Verification: `backend/tests/test_auth_and_memory.py`

## Problem

On a serverless host the process can restart between two messages. Without persistence the agent forgets the customer's name, the amount in an open simulation and any pending authentication step. Short follow-ups such as "¿y en 6 cuotas?" then fail.

## Requirements

- **AC-004.1** A follow-up that only changes one slot (installments) reuses the previously stated amount.
- **AC-004.2** The agent can answer "¿cómo me llamo?" and "¿de qué estábamos hablando?" from stored context, without a provider, when the answer is a stored slot.
- **AC-004.3** After each turn the server returns a checkpoint signed with HMAC-SHA256 and bound to the session id.
- **AC-004.4** A checkpoint is used only if the signature, the session id, the size (at most 16 384 characters) and the age are valid. Otherwise it is ignored.
- **AC-004.5** Restored turns are masked again. The OTP is kept only as a salted hash.
- **AC-004.6** "Nueva conversación" starts a new session id with empty memory. Nothing from the previous thread leaks into it.
- **AC-004.7** A greeting alone gets a short reply that uses the name when known and lists what the agent can do.
- **AC-004.8** The trace states whether the context came from a restored checkpoint.
- **AC-004.9** Context assembly enforces `context_token_budget` (default 1200 tokens): pinned state comes first, then a bounded rolling summary of older turns (at most 25% of the budget), then the most recent turns that fit.
- **AC-004.10** When turns fall outside the recent window or exceed the token budget, they are deterministically compacted into a PII-masked `rolling_summary` stored on the session and carried inside the signed checkpoint so earlier facts survive both long threads and cold starts.

## Limits and non-goals

- Recent turns plus a bounded rolling summary of older turns are kept within `context_token_budget`. There is no cross-session memory.
- Time limits follow spec 002 (idle, active task, authentication, hard cap).
- The checkpoint is integrity-protected, not encrypted. It contains no raw personal data by AC-004.5.

## Failure behavior

Invalid checkpoint: continue as a fresh session without an error. Provider unavailable during a recap: answer from the stored slots in code.
