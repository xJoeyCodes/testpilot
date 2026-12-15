# Running a payment analysis

From the repository root, use Python 3.12, uv, Git with the full fixture history, and a local Docker Engine in Linux-container mode. Configure `GEMINI_API_KEY` and `GEMINI_MODEL` in the process environment or a local `.env`. Choose a structured-output-capable model available to that key. The API starts and serves existing reports with either setting blank. The earlier `TESTPILOT_GEMINI_API_KEY` and `TESTPILOT_GEMINI_MODEL_ID` names are also accepted.

```shell
uv sync --locked
uv run --locked python evaluation/payment_api/prepare_scenarios.py
docker build -f docker/payment-runner/Dockerfile -t testpilot-payment-runner:step3 .
uv run --locked uvicorn backend.app.main:create_app --factory
```

The preparation command creates three deterministic Git refs from the verified Step 2 patches using a temporary index. It can be rerun. All three scenarios use the original payment implementation as the reference. Only the neutral scenario ID, source changes, excerpts, baseline tests, and requirements enter the workflow. The evaluation suite and its expected failures stay outside model inputs.

## Submit and poll

| Request | Response |
| --- | --- |
| `GET /api/v1/scenarios` | Available IDs and local revision pairs |
| `POST /api/v1/analyses` with `{"scenario_id":"payment-1"}` | HTTP 202 with a run UUID |
| `GET /api/v1/analyses/{run_id}` | Current stage, status, plan, attempts, execution results, investigation, model call metrics, errors, and final report |

Poll until status is `completed` or `error`. Each run has an atomically replaced JSON file under `reports/analyses/`. FastAPI runs the graph in a background task in the local service process. Restarting the service preserves saved snapshots. Submit a new run if a process restart interrupted an active task.

## How the graph uses evidence

1. **Retrieve context.** Resolve local refs to immutable commit IDs and read the approved payment fixture.
2. **Plan.** Gemini produces structured risks, affected functions, severities, proposed tests, expected behaviour, and source references. Validate citations against the supplied excerpts and requirement lines.
3. **Generate.** Gemini writes one Pytest function per planned scenario. A supplied function-scoped fixture exposes wallet creation, transfers, and balance reads through the app's HTTP API.
4. **Validate.** Parse the model response with Pydantic and compile its Python AST. Enforce the fixture interface, planned function names, and a post-transfer balance assertion in each case.
5. **Execute.** Run baseline and generated suites separately in restricted Docker on the reference and candidate. Use identical generated code on both. Preserve each attempt. A syntax or generated-suite collection error permits one regeneration across the whole run.
6. **Investigate.** When checks fail or execution evidence is incomplete, send the investigator the observed statuses, test evidence, requirements, and source. Validate evidence identifiers and source citations. An application-defect hypothesis requires a matching test that passed on the reference and failed on the candidate.
7. **Report.** Derive the outcome from execution results. `regression_observed` identifies a differential test failure, `checks_passed` requires all four suites to pass with executed tests and no skips, and `inconclusive` covers incomplete evidence. The model's explanation stays alongside the measured results.

Each graph node records progress in shared typed state. Model calls record latency and token counts when supplied by Gemini. A missing key, inaccessible model, invalid structured response, or unavailable Docker runtime produces diagnostics. The runner executes generated tests exclusively in Docker. Normal automated workflow tests use a mock model and simulated runner results.

[Gemini structured output](https://ai.google.dev/gemini-api/docs/structured-output) · [LangGraph Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api) · [Docker runner setup](CODE-INTELLIGENCE.md)
