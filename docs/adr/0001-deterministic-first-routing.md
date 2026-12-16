# ADR 0001: Deterministic first routing

Status: accepted

## Context

Most contacts are unambiguous ("perdí mi tarjeta", "cuándo vence"). A model call adds latency, cost and a chance to be wrong or be attacked.

## Decision

Route in tiers: safety preemption, FSM continuation, lexical fast path, then a model only for ambiguous text. Urgent cases (lost card, fraud) never wait for a model.

## Consequences

- Median latency on common contacts is a few milliseconds and costs nothing.
- Fast-path thresholds need tests and golden cases, otherwise they drift.
- A provider outage only affects the ambiguous minority.
