# Product brief

## Context

Consumer-credit issuers in Uruguay get most of their support volume from a short list of repeated contacts. Operators answer them by hand, and the cost shows up as slow replies, inconsistent numbers and risky shortcuts on authentication.

## Goal

A support agent that answers the repeated contacts in real time, with low latency, and hands everything else to a person. Answers must be safe to put in front of a customer without review.

## Users

- **Cardholder** writing from a phone, often in a hurry or upset.
- **Operator** who receives tickets and handoffs and needs the context already summarized.
- **Reviewer** (engineering or risk) who must judge quickly whether the system is trustworthy.

## Scope

Eleven contacts: three authenticated account reads, two knowledge questions, two sales flows, two urgent tickets, a human handoff and an out-of-scope reply. The table lives in `specs/001-intent-router-and-fsm.md`.

## Out of scope

Underwriting decisions, real core-banking or SMS integration, open-ended agent loops, long-term memory across sessions.

## Success measures

| Measure | Target | Source |
|---|---|---|
| Golden dataset pass rate | 100% | `specs/003-evaluation-harness.md` |
| Unsafe cases passed by the unprotected baseline | reported next to ours | evaluation runner |
| Median latency on deterministic paths | under 10 ms | evaluation runner |
| Secrets found in the repository | 0 | `scripts/check_secrets.py` |
| Hallucinated figures in account or finance replies | 0 | replies drafted in code |

## Risks

Prompt injection (direct and through retrieved text), PII leakage, quota abuse on a public demo, model outage, and an angry customer being stuck in a loop.
