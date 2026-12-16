# Tasks

Ordered by slice from `docs/plan.md`. `[T]` marks a test task, `[P]` a task that can run in parallel with its neighbors. Each implementation task depends on the test task above it.

## Slice 1: security boundary (spec 002)

- [x] T101 [T] Tests for PII masking, direct injection rules and encoded payloads
- [x] T102 [T] Test that no secret-shaped string exists in tracked files
- [x] T103 Settings, response schemas
- [x] T104 [P] PII masker (C.I., Luhn PAN, CVV, email, phone)
- [x] T105 [P] Injection firewall (NFKC, zero-width strip, Base64 decode, rules)
- [x] T106 Secret scanner script, wired to CI

## Slice 2: sessions, authentication, memory (specs 002, 004)

- [x] T201 [T] Tests for OTP expiry and lockout, TTL rules, signed checkpoints
- [x] T202 SQLite storage and seeded demo customers
- [x] T203 OTP authentication with hashed codes and constant-time compare
- [x] T204 Signed checkpoints (HMAC, session binding, size and age checks)
- [x] T205 Dual-TTL memory and context assembly

## Slice 3: knowledge (spec 001)

- [x] T301 [T] Tests for retrieval, grounding gate, indirect injection, `Decimal` math
- [x] T302 Knowledge base and hybrid retrieval (BM25 + TF-IDF, reciprocal rank fusion)
- [x] T303 [P] Installment math
- [x] T304 [P] Citation and outbound verifier

## Slice 4: routing and orchestration (spec 001)

- [x] T401 [T] Tests for flows, anger escalation, handoff, quota guard, provider rotation
- [x] T402 Frustration detector
- [x] T403 Quota guard and model client with rotation and fallback
- [x] T404 Tiered router
- [x] T405 Orchestrator
- [x] T406 HTTP API

## Slice 5: evaluation (spec 003)

- [x] T501 [T] API and evaluation tests
- [x] T502 Golden dataset and plain-chatbot baseline
- [x] T503 Runner, saved results, CI gate

## Slice 6: workbench (spec 005)

- [x] T601 Chat, inspector, quick scenarios
- [x] T602 Evaluation tab
- [x] T603 Conversation threads and new conversation

## Slice 7: delivery

- [x] T701 Vercel, Docker, environment sync script
- [x] T702 README and process notes

## Open

- [ ] T801 Add a token-budgeted context window and rolling summary of older turns (spec 004 currently keeps a fixed number of turns)
- [ ] T802 Measure model-routed latency and cost on real provider calls, not only the offline path
- [ ] T803 Larger golden dataset, with cases sourced from real contact logs
