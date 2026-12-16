# ADR 0004: Provider and model rotation with a code fallback

Status: accepted

## Context

The demo is public and runs on free tiers. Quotas are per project and models differ in how they handle structured output.

## Decision

Keep an ordered pool of keys and models behind one OpenAI-compatible client. Rotate on 400, 404, 429 and 5xx. When every candidate fails, the router falls back to the deterministic rules and the reply is built in code.

## Consequences

- One failing model does not take the demo down.
- A per-IP window and a daily call cap protect the quota.
- Behavior with models disabled is covered by tests and the evaluation runner.
