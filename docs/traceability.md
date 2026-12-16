# Traceability

| Spec | Proven by |
|---|---|
| 001 routing and flows | `backend/tests/test_orchestrator_flows.py`, `test_frustration_and_handoff.py`, golden cases `RT-*`, `OOS-*`, `FRUST-*`, `MATH-*`, `P1-*` |
| 001 knowledge | `backend/tests/test_rag_and_finance.py` |
| 002 security | `backend/tests/test_pii_and_firewall.py`, `test_secrets_hygiene.py`, `test_budget_and_litellm.py` |
| 002 and 004 memory and auth | `backend/tests/test_auth_and_memory.py` |
| 003 evaluation | `backend/tests/test_evals_and_api.py`, `python -m backend.evals.runner` |
| 005 UI | `npm run build` and manual check at 1440 px and 390 px |
