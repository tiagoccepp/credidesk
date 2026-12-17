# Spec 005: Review workbench UI

Status: accepted
Verification: `cd frontend && npm run build` (type check), manual check at 1440 px and 390 px

## Problem

A reviewer decides in seconds whether the system is trustworthy. A transcript alone does not show routing, evidence or cost.

## Requirements

- **AC-005.1** One vertical flow on mobile (390 px) with no horizontal scroll. Chat and trace are side by side on desktop.
- **AC-005.2** Each reply shows its execution path, latency and whether a model was consulted.
- **AC-005.3** An inspector shows the router decision, cited sources, structured artifact (ticket, lead, account read), security verdicts, memory state and budget for the selected turn.
- **AC-005.4** Quick scenarios cover the main flows and the attack cases (direct and indirect injection) without typing.
- **AC-005.5** An evaluation tab shows the golden dataset results and the comparison with the unprotected baseline.
- **AC-005.6** The user can start a new conversation, switch between recent ones and delete one. Threads persist in the browser.
- **AC-005.7** Text contrast is at least 4.5:1, touch targets at least 44 px, and motion respects `prefers-reduced-motion`.
- **AC-005.8** The interface never names the model vendor or the proxy in the header.
- **AC-005.9** Structured artifacts (authorized balance, installment quotes, P1/handoff tickets, commercial leads, and firewall blocks) render inline as compact summary cards inside the chat transcript so reviewers see business value without opening raw JSON.
- **AC-005.10** The empty state presents verified system guarantees and 1-click guided scenarios, the header links to the GitHub repository, and the memory inspector reports rolling summary compaction tokens (`rolling_summary_tokens`).

## Non-goals

Authentication of the reviewer, analytics, theming.
