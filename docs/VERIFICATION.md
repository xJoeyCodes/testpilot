# Final verification

The local verification on 16 December 2026 used Python 3.12.16, uv 0.13.15, Node 22.17 and Chrome on Windows. The prototype is ready for a recorded replay demonstration. A complete live demonstration needs a configured Gemini account and Linux Docker runtime.

| Check | Command or procedure | Observed result |
| --- | --- | --- |
| Python lock | `uv lock --check --offline` and `uv sync --locked --offline` | The lock matched the configuration and uv checked the installed environment. |
| Python suite | `.venv/Scripts/python.exe -m pytest backend/tests demo_apps/payment_api/tests evaluation/payment_api/tests -q --tb=short` | 58 passed, including the mocked workflow, runner and artifact tests, gate tests, and both clean payment suites. An earlier run using the shared Windows temp cache encountered access errors. |
| Python style | `.venv/Scripts/ruff.exe check .` and `.venv/Scripts/ruff.exe format --check .` | Lint and formatting passed. |
| Isolated variants | `.venv/Scripts/python.exe -m evaluation.payment_api.verify` | Default baseline 3/3 and held-out 5/5. Every candidate passed 3/3 baseline and failed its targeted control, with 4/5 held-out passing. |
| Replay | `.venv/Scripts/python.exe -m evaluation.payment_api.benchmark --mode replay --output reports/evaluation/stage7-replay` | Exit 0. All three cases assessed. The saved artifacts also back the local dashboard's replay dataset. |
| CLI gate | `uv run --locked python -m backend.app.qa.quality reports/evaluation/replay/payment-1.json`, repeated for payment-2 and payment-3 | All returned `BLOCK` and exit 1. |
| Frontend | `npm.cmd ci --offline --no-audit --no-fund`, `npm.cmd run lint -- --max-warnings 0`, `npm.cmd run typecheck` and `npm.cmd run build` | The clean install, lint, type check and production build passed in a temporary checkout outside OneDrive. |
| Browser | `npm.cmd run test:e2e` against the production dashboard and FastAPI, with `TESTPILOT_CHROME` set to the installed Chrome | Three tests passed. The browser verified single submission, saved report reload, gate evidence, keyboard tabs, responsive widths and error states. The generated code copy was checked separately. |
| Restricted runner | Called `run_payment_tests("payment-api", REFERENCE)` | Returned `infrastructure_error` with `Docker CLI is not installed`. The Docker build and actual resource enforcement require a Docker host. |

FastAPI served health, Swagger, OpenAPI and scenario requests with HTTP 200. An unknown scenario, a request with an extra field and a malformed UUID returned 422. A well-formed absent UUID returned 404. During concurrent submission testing, Windows temporarily denied a snapshot replacement. After adding bounded retries, two concurrent submissions produced separate UUIDs and both reached their persisted terminal `REVIEW` decision. Gemini settings were blank, so the runs stopped at planning. The benchmark values and screenshot evidence come from deterministic replay. [Evaluation results](EVALUATION.md)

The GitHub Actions definition was inspected, and its payment verification, benchmark and gate expectations were exercised locally. Remote workflow status was outside this verification. [CI configuration](../.github/workflows/quality.yml)
