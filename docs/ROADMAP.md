# TestPilot roadmap

| Stage | Deliverable | Done when |
| --- | --- | --- |
| **0. Project context** | README, agent instructions, architecture, and roadmap | Documentation is internally consistent and saved in local Git commits. |
| **1. Backend foundation** | Locked Python 3.12 uv project, FastAPI health and metadata endpoints, typed responses, Swagger UI, and Ruff | Locked dependencies sync, HTTPX-backed endpoint tests and lint pass, and Uvicorn starts locally. |
| **2. Payment sandbox** | Synthetic payment service, explicit business requirements, baseline Pytest suite, and reproducible good and regressed fixture revisions | Baseline tests pass on both revisions. A held-out evaluation test demonstrates the duplicate debit on the regressed revision and passes on the good revision. |
| **3. Code intelligence and test execution** | Git diff and AST context builder, local fixture approval, and restricted Docker runner | A known scenario executes against both revisions. The runner records collected tests, logs, exit codes, and available coverage. Rejected targets and timeouts yield explicit errors. |
| **4. AI workflow** | LangGraph orchestration with Gemini structured risk analysis, scenario selection, Pytest generation, and evidence-based triage | A live run against the approved fixture produces and executes a test. Recorded results capture whether the test exposed the seeded defect. |
| **5. Evaluation and CI/CD** | Held-out evaluation, local JSON reports, and a GitHub Actions quality gate using the CLI | A verified clean run passes the gate, a verified regression blocks it, and incomplete evidence yields a distinct inconclusive result. Evaluation records actual outcomes and the number of attempts. |
| **6. Frontend dashboard** | Next.js, React, TypeScript, and Tailwind CSS report viewer | The dashboard reads a persisted run through FastAPI and displays risks, tests, assertion evidence, triage, and the gate outcome. |
| **7. Final verification and demonstration** | Reproducible run instructions and an end-to-end demo backed by saved execution evidence | A live Gemini-generated test passes on the base and fails on the candidate while baseline tests pass. The report, CLI gate, and dashboard agree, and the documentation records measured results and limitations. |

The critical path is stages 1–5. Use one seeded defect, one workflow, and one report view. Keep the dashboard to the evidence needed for the demo. Optional Playwright, k6, and advanced self-healing work follows core verification.
