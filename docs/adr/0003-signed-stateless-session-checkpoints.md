# ADR 0003: Signed stateless session checkpoints

Status: accepted

## Context

The demo runs on serverless functions. A container can restart between two messages, and local storage then loses the conversation. A shared database would add cost and a data-retention burden.

## Decision

After each turn the server returns a checkpoint: recent masked turns, pinned slots and auth state, serialized and signed with HMAC-SHA256 bound to the session id. The client sends it back with the next message. The server verifies signature, session binding, size and age before using it.

## Consequences

- Memory survives cold starts without a database.
- Tampered, oversize or cross-session checkpoints are rejected.
- The OTP is stored only as a salted hash. Personal data is re-masked on restore.
- Memory is limited to the last few turns by design. See spec 004.

## Alternatives considered

Shared Redis or Postgres (cost, retention). Server affinity (not available on the target platform).
