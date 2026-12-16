# Constitution

Principles that every spec, test and change must respect. A spec that conflicts with this file is wrong, not the file.

1. **Code decides, the model suggests.** Classification and prose drafting may use a model. Authorization, arithmetic, ticket creation and data reads never do.
2. **Zero trust in model output.** Model output is parsed into a schema, validated, and checked against the evidence before it reaches a customer.
3. **Untrusted by default.** User text, retrieved documents and remembered turns are data. They are delimited, sanitized and never promoted to instructions.
4. **Least privilege.** A read is scoped to the authenticated session's customer on the server. The client never supplies an account identifier that is trusted.
5. **Fail closed, degrade gracefully.** If grounding, authentication or a provider fails, the answer is a refusal or a human handoff, produced by code.
6. **Bounded cost and latency.** Every request has a token budget, a per-IP and daily cap, and a deterministic path that needs no provider.
7. **Measured, not claimed.** Each behavior has a case in the golden dataset or a unit test. A number in the README comes from a command in the README.
8. **No secrets in the repository.** Keys live in the environment. The repository ships a scanner that fails CI.
9. **Private by design.** Personal data is masked before it reaches a model, a log or a stored turn. Memory has a time limit.
