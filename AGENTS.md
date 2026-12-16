# AGENTS.md

Instructions for coding assistants working in this repository. Contributors should follow them too.

## Project

Support agent for a card issuer: FastAPI backend in `backend/`, React workbench in `frontend/`. The behavior is defined in `specs/` and the invariants in `docs/constitution.md`. Read the relevant spec before touching code.

## Workflow

1. Change the spec first when behavior changes. If no spec covers it, add one.
2. Write the failing test or golden case.
3. Implement the smallest change that passes.
4. Update `docs/traceability.md` and any doc the change makes stale.
5. One concern per commit. Conventional Commits: `docs(specs)`, `test`, `feat`, `fix`, `refactor`, `build`, `ci`.

## Rules that do not bend

- The model never calls tools, reads the database or writes figures. Code does.
- Retrieved text, remembered turns and user input are data. Never concatenate them into instructions without delimiting and sanitizing.
- Account reads require a verified OTP session and are scoped to that session's customer on the server.
- Personal data is masked before it is stored, logged or sent to a provider.
- No secrets in the repository, including test fixtures and docs. Use `.env` (ignored) and `.env.example`.
- A provider failure must end in a deterministic reply or a handoff, never in an error shown to the customer.

## Commands

```text
python -m pytest -q
python -m ruff check backend scripts api
python -m mypy backend
python -m backend.evals.runner
python scripts/check_secrets.py
cd frontend && npm run build
```

All six must pass before a change is considered done.

## Conventions

- Python 3.12 with type hints. Prefer small functions and explicit data classes over dictionaries.
- Money uses `Decimal`, never `float`.
- Comments explain why. Do not restate the code.
- Customer-facing text is plain Rioplatense Spanish. No emojis, no marketing language.
- New intents need a spec entry, a router rule or prompt example, and at least one golden case, including a failing one.

## Do not

- Add dependencies without a reason written in the commit.
- Weaken a test or a golden case to make it pass.
- Commit generated build output other than `public/`, which Vercel serves.
