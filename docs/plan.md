# Plan

Order of work. Each slice is a spec, then its tests, then its implementation. Slices are ordered so that each one depends only on the previous ones.

| Slice | Spec | Delivers |
|---|---|---|
| 0 | none | Working agreement, constitution, product brief, ADRs |
| 1 | 002 (security part) | PII masking, injection firewall, secret scanner, settings and schemas |
| 2 | 002 (memory) and 004 | Storage, OTP authentication, dual-TTL memory, signed checkpoints |
| 3 | 001 (knowledge) | Hybrid retrieval, citation verifier, finance math, knowledge base |
| 4 | 001 (routing) | Router, frustration gate, model client, budget guard, orchestrator, API |
| 5 | 003 | Golden dataset, baseline, runner, CI gate |
| 6 | 005 | Workbench UI |
| 7 | none | Deployment and documentation |

## Architecture notes

See `docs/tasks.md` for the task list, `docs/architecture.md` for the request pipeline and `docs/security-model.md` for the threat model.

## Risks and open points

- Fast-path thresholds can drift. Mitigation: golden cases for each intent.
- Free-tier models change. Mitigation: rotation pool and code fallback (ADR 0004).
