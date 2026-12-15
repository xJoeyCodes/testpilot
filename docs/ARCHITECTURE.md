# TestPilot architecture

## Runtime and data flow

1. A CLI or FastAPI endpoint starts a run from the same Python service. A request selects an approved local fixture repository and a base and candidate Git revision. Pydantic validates requests, workflow state, and reports. The service resolves immutable commit IDs and verifies the repository against a local allowlist.
2. The context builder reads the Git diff, selected payment requirements, and bounded excerpts from changed modules and baseline tests. Python AST identifies changed functions and nearby test entry points. Held-out tests and defect labels reside outside the eligible context paths.
3. LangGraph sequences risk analysis, missing scenario selection, test generation, execution, evidence-based triage, and report persistence. Gemini via the Google Gen AI SDK returns structured risks, scenarios, test source, and triage. Pydantic validates each response. Invalid responses produce a bounded retry or a recorded workflow error. The workflow gives the model no shell or Docker access.
4. The host validates and stages generated test source. The Docker runner executes baseline and generated tests in separate invocations. It runs the same generated tests against clean snapshots of both revisions and collects exit codes, Pytest results, logs, and Coverage.py output when available.
5. The reporting service combines execution records, evidence-linked triage, and a deterministic gate decision. It persists one JSON report per run. The CLI returns a gate exit code for GitHub Actions. FastAPI serves reports to the Next.js dashboard. HTTPX supports backend API tests.

## Payment fixture

The synthetic payment service stores exact Decimal balances with two fractional places for USD and six for simulated USDC. A successful payment debits and credits the same amount once. A matching retry returns the original result. Rejections leave balances and completed payments unchanged. The [fixture requirements](../demo_apps/payment_api/requirements.md) specify the HTTP and financial contract. Limit payment fixture context to its app files, baseline tests, requirements, and a source-only diff. The separate evaluation directory holds the regression patches, defect metadata, and held-out tests.

## Execution boundary

- Keep Gemini credentials in the host process. Stage only the approved fixture snapshot and generated tests for each run. Use a prebuilt runner image with dependencies installed, a non-root user, disabled networking, a read-only root filesystem, a bounded writable scratch area, dropped Linux capabilities, and no Docker socket or host credentials. Apply CPU, memory, process, and wall-clock limits.
- Parse generated Python with AST and reject unsupported syntax or imports under the demo policy before execution. AST checks catch common unsupported constructs. The Docker configuration provides limited isolation for this local demo.
- Retain assertion details and fixture state needed to investigate a failure. Exclude held-out cases and defect labels from model context, including triage input. Store run artifacts outside the fixture snapshot.

## Evidence and gate

Persist commit IDs, risk and scenario results, test identifiers and source, execution status per revision, available coverage, triage, and gate reasons. Identify failures by test and captured assertion. Record errors such as a timeout, runner failure, or missing report separately from a test assertion failure.

A candidate baseline assertion failure or a generated test that passes on the base and fails an assertion on the candidate blocks the gate. Otherwise, require successful baseline runs and at least one generated test, with all generated tests passing on both revisions. Missing evidence or a generated test that fails on the base yields an inconclusive result. Both a block and an inconclusive result return nonzero exit codes.
