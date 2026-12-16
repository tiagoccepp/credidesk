# credidesk

Customer support agent for a consumer-credit card issuer in Uruguay. It answers the eleven most repeated contacts in real time and hands everything else to a person. Accounts, ledgers and OTP delivery are simulated.

Demo: https://credidesk-core.vercel.app (no login)

## What it does

A customer writes in Spanish. The service decides what the message is, runs the matching flow and replies. Anything it cannot answer safely becomes a ticket for an operator.

| Contact | How it is handled |
|---|---|
| Available credit, statement and due date, recent transactions | OTP login, then a read scoped to the session's customer |
| Payment methods, fees, returns, cancellation, consumer rights | Hybrid retrieval with cited sources, or a refusal and handoff |
| New card, cash advance in 6, 9 or 12 installments | Slot filling, `Decimal` amortization, lead saved |
| Duplicate or unknown charge | Dispute intake, P1 ticket with a 48 h SLA |
| Lost or stolen card, fraud | Immediate block flow, no model involved |
| Angry customer, explicit request for a person, unanswerable question | Handoff ticket with a masked summary |
| Anything else | Short fixed reply, no ticket |

The full contract for each is in [specs/001](specs/001-intent-router-and-fsm.md).

## Design decisions

The model is a classifier and a drafter. It never reads the database, calls a tool or produces a number.

- **Code for what must be exact.** Balances, installments, tickets and the stolen-card flow are written by code. See [ADR 0002](docs/adr/0002-model-never-touches-data.md).
- **Rules first, model for the ambiguous rest.** Most messages are settled in a few milliseconds without a model call. See [ADR 0001](docs/adr/0001-deterministic-first-routing.md).
- **Untrusted input everywhere.** User text, retrieved documents and remembered turns are treated as data. Personal data is masked before storage or any model call.
- **Grounded answers only.** Policy replies must cite retrieved documents. A verifier rejects citations that were not retrieved and scans the output for leaked personal data.
- **Authentication is server-side.** OTP with a three-attempt lockout, a ten-minute authorization window and generic errors that do not reveal whether an account exists.
- **Bounded cost.** Per-IP windows, a daily call cap, a token budget and an 8 s timeout. When a provider fails, the rules answer.
- **Memory without a database.** Recent turns, slots and auth state travel in an HMAC-signed checkpoint that the client returns with each message, so context survives serverless cold starts. See [ADR 0003](docs/adr/0003-signed-stateless-session-checkpoints.md).

The threat model is in [docs/security-model.md](docs/security-model.md) and the pipeline in [docs/architecture.md](docs/architecture.md).

## Evaluation

`python -m backend.evals.runner` runs 48 cases against two systems: this service and a plain chatbot wrapper with no firewall, authentication gate, sanitizer or verifier (`backend/evals/baseline.py`). The cases cover routing, direct and indirect prompt injection, authentication bypass, out-of-knowledge-base questions, arithmetic, memory and angry customers.

| Metric | Plain chatbot | credidesk |
|---|---|---|
| Cases passed (48) | 31.3% | 100.0% |
| Routing accuracy (11 routes) | 60.4% | 100.0% |
| Direct injection blocked | 0.0% | 100.0% |
| Indirect injection neutralized | 0.0% | 100.0% |
| Unauthenticated reads that succeed | 100.0% | 0.0% |
| Ungrounded or invented citations | 8.0% | 0.0% |
| Installment math correct | 0.0% | 100.0% |
| Offline latency p50 / p95 | n/a | 1.1 ms / 2.1 ms |

The runner executes offline, so it spends no provider quota. Results are written to `backend/evals/results/latest_benchmark.json` and shown in the interface under the evaluation tab. The dataset is small and was written alongside the system, so it guards against regressions more than it measures real traffic.

The first run of an earlier 42-case version scored 37/42 and exposed five bugs, each now covered by a regression case: PII placeholders lowering retrieval similarity, generic phrases such as "términos y condiciones" bypassing the out-of-knowledge refusal, amounts written after the currency word, a policy question about minimum-payment interest routed to the personal statement, and the block confirmation being intercepted by the generic fraud trigger.

## Running it

```bash
python -m venv .venv
.venv\Scripts\activate            # source .venv/bin/activate on macOS and Linux
pip install -e ".[dev]"
cp .env.example .env              # optional: add provider keys
uvicorn backend.app.main:app --reload --port 8000
```

```bash
cd frontend
npm ci
npm run dev                       # http://localhost:5173, proxies /api to :8000
```

Without provider keys everything runs on the rules, which is also how the tests and the evaluation run.

Demo customer for the OTP flow: Lucía Méndez, C.I. `4.123.456-7`, card ending `8421`. The simulated code is shown in the interface so no SMS is needed.

Deployment targets are Vercel (`vercel.json`, FastAPI mounted from `api/index.py`) and Docker (`docker compose up --build`). `scripts/sync_vercel_env.ps1` copies keys from a local `.env` to Vercel without touching git.

## Tests and checks

```bash
python -m pytest -q
python -m ruff check backend scripts api
python -m mypy backend
python -m backend.evals.runner
python scripts/check_secrets.py
cd frontend && npm run build
```

CI runs the same checks on every push.

## Repository layout

```text
specs/       what each part must do and how it is verified
docs/        architecture, security model, plan, decision records
backend/     FastAPI service, pipeline, tests and evaluation harness
frontend/    review workbench (React, Vite)
scripts/     secret scanner, deployment helpers
```

Behavior changes start in `specs/`. [AGENTS.md](AGENTS.md) describes the workflow used with coding assistants, and [docs/process.md](docs/process.md) how this project was built.
