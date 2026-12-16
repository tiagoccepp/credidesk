# Process

## How the project is run

Each part of the system has a spec in `specs/` that states the problem, the requirements, what is out of scope and how it is verified. Requirements are written so a test can fail them. Choices with real alternatives get a short record in `docs/adr/`. `docs/plan.md` orders the work into slices and `docs/traceability.md` lists which test backs which spec.

Coding is done with an AI assistant (Google Antigravity). The assistant gets the spec and `AGENTS.md`, proposes tests and code, and a person reviews the diff. Nothing is accepted on the assistant's word: tests, the evaluation harness, the linter and the secret scanner decide.

## Review checklist

- Does the change trace back to a spec, or does it need one?
- Could model output, retrieved text or a remembered turn change what the code does?
- Is every number in a reply produced by code?
- Is there a test or a golden case that fails without this change?
- Do the docs still match the behavior?

## About the history

The commit history was reorganized from an earlier working prototype into slices that read as spec, then tests, then implementation. Commit dates are the real ones. The prototype's code was not rewritten for this.
