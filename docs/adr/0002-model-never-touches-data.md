# ADR 0002: The model never touches data or tools

Status: accepted

## Context

Giving a model tool access means a prompt injection can become a data read or a write. Balances, installments and ticket numbers must also be exact.

## Decision

The model only returns a structured classification, or prose over already sanitized retrieved text. Code performs authentication, reads, `Decimal` arithmetic and ticket creation, and writes those replies itself. A verifier checks citations and scans outbound text.

## Consequences

- No tool-calling surface to defend.
- Replies with figures are reproducible and testable.
- Less "natural" wording on account replies, accepted on purpose.
