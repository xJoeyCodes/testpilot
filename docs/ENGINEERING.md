# Engineering decisions

## Runtime and state

FastAPI schedules a LangGraph run in a background task. [`AnalysisStore`](../backend/app/api/analyses.py) writes a temporary JSON file and atomically replaces the previous snapshot under a process lock. A run UUID identifies the saved report. Snapshots survive a restart. An interrupted background job needs a new submission. One service process and local storage keep setup small for a three-scenario demo.

The Next.js [proxy](../frontend/app/api/testpilot/%5B...path%5D/route.ts) forwards an allowlist of same-origin requests to FastAPI. The [analysis hook](../frontend/hooks/use-analysis.ts) keeps the UUID in the URL, polls until a terminal state, cancels outstanding reads on navigation, and fetches the terminal gate separately. The [evaluation routes](../backend/app/api/evaluations.py) check scenario, mode and run identity before linking a saved report.

## Source and requirements

[`repository.py`](../backend/app/qa/repository.py) reads approved payment modules, baseline tests and requirements at resolved local Git commits. The diff is limited to application source. Byte limits, a fixed path allowlist and recognizable credential-pattern checks bound the input. Patches, answer keys, held-out tests and benchmark outputs are outside these paths.

[`build_repository_context`](../backend/app/qa/context.py) maps diff hunks to candidate line ranges. Python AST extracts function, class and import locations. Shared terms select related source and test excerpts. Each excerpt carries its path, revision and line range, so citations can be checked. Lexical matching can miss relationships without shared terms.

## Workflow and evidence

[`graph.py`](../backend/app/workflow/graph.py) passes a typed `Analysis` between context, planning, generation, validation, execution, investigation and report nodes. Each node persists its stage, time and safe diagnostics. Planning and generation receive bounded context. Investigation also receives recorded test evidence. Nodes communicate through workflow state.

The [Gemini adapter](../backend/app/workflow/model.py) loads credentials server-side, requests JSON using Pydantic-derived schemas and records returned token counts. Pydantic parses each response. [Validation](../backend/app/workflow/validation.py) checks requirement and source citations, compiles the generated AST and restricts it to planned functions, the supplied payment interface and supported assertions. Each test must assert a post-transfer balance. The graph permits one regeneration for syntax or collection, and checks prior assertions on collection repair. A failed application assertion goes to investigation.

The [Docker runner](../backend/app/qa/runner.py) copies approved source and selected tests to a disposable directory, mounts it read-only, and starts a prebuilt image with no external network or Docker socket mount. Credentials stay in the host model client. Execution uses a non-root UID, dropped capabilities, CPU, memory and process ceilings, bounded writable scratch space, and a wall-time limit. The [driver](../docker/payment-runner/driver.py) returns JUnit, coverage and logs in a JSON envelope. [Artifact parsing](../backend/app/qa/artifacts.py) distinguishes assertions, setup or collection errors, infrastructure failures, and unusable reports. The AST restrictions supplement the local Docker boundary. Production execution would require stronger isolation and independent resource and artifact controls.

The investigator provides a cited hypothesis with explicit uncertainty. The report and [quality gate](../backend/app/qa/gate.py) use the same paired execution evidence. A matched assertion failure on the candidate with a reference pass can block the gate. A pass requires complete valid suites on both revisions. Missing, invalid or contradictory evidence can require review. The benchmark applies an additional scenario-specific relevance check before counting detections.

## Payment and evaluation design

[`Ledger.transfer`](../demo_apps/payment_api/app/ledger.py) checks fixed-scale Decimal amounts, then handles idempotency, funds, currency and updates under a single lock. Exact decimal strings and USD and USDC scale limits make precision part of the contract. A successful transfer subtracts and adds the same amount. Matching retries return the original payment and leave balances intact. Failed payments preserve both balances and completed records.

[`prepare_scenarios.py`](../evaluation/payment_api/prepare_scenarios.py) reconstructs neutral candidate refs from a pinned reference and pinned patches through a temporary Git index. The working payment app remains correct. [Held-out verification](../evaluation/payment_api/verify.py) checks that baseline cases still pass and the expected control fails on each variant. The [benchmark](../evaluation/payment_api/benchmark.py) compares paired runs of the same tests and uses observed payments to judge relevance. Deterministic replay executes reviewed tests with a model double and provides a repeatable demo without Gemini or Docker.

The payment fixture resets in memory and has no external financial dependencies. Evaluation covers three hand-seeded changes to one service. Model output and latency can vary between live runs. Local tasks, Git fixtures and JSON reports fit this scope. Production use would need durable scheduling, access controls, stronger execution isolation and a broader benchmark. [Evaluation methodology](EVALUATION.md)
