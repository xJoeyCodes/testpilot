# TestPilot

TestPilot is an independent portfolio proof of concept for AI-assisted quality engineering in financial payment systems. The project is motivated by the AI-Native QA Automation Engineer role at BVNK and uses public payment-domain concepts. TestPilot has no affiliation with BVNK and uses its own simulated payment service. [BVNK public documentation](https://docs.bvnk.com/)

## Demonstration

The planned demo introduces an idempotency regression that allows two debits when a client retries a payment with the same key. Baseline tests pass on the changed revision. TestPilot reads the Git diff and payment requirements, identifies the missing retry scenario, and uses Gemini to generate a Pytest test. The same generated test runs in Docker against both revisions. It should pass on the known-good revision and fail on the changed revision with evidence of the duplicate debit. TestPilot uses the run evidence to investigate the failure and emits a JSON report and a CI gate result.

## Scope and status

Step 1 provides the local backend and its verification commands. The payment regression demonstration is planned for later milestones.

- Backend and workflow use Python 3.12, uv, FastAPI, Pydantic, HTTPX, LangGraph, and Gemini through the Google Gen AI SDK.
- Verification uses Pytest, Coverage.py, restricted Docker execution, and GitHub Actions. Hypothesis or Faker can support synthetic cases where useful.
- Reports are stored locally as JSON and presented in a Next.js, React, TypeScript, and Tailwind CSS dashboard.
- PostgreSQL, pgvector, Redis, Celery, authentication, Kubernetes, AWS deployment, billing, multi-tenancy, and GitHub App installation are deferred. Playwright, k6, and advanced self-healing are optional once the core demo works.

## Run the backend

From the repository root, with uv installed:

```shell
uv sync --locked
uv run --locked uvicorn backend.app.main:create_app --factory
```

| Endpoint | Purpose |
| --- | --- |
| `GET /` | Application name, version, and environment |
| `GET /api/v1/health` | Service liveness (`{"status":"ok"}`) |
| `GET /docs` | Swagger UI at `http://127.0.0.1:8000/docs` |
| `GET /openapi.json` | OpenAPI schema |

Copy `.env.example` to `.env` to override local settings. Process environment variables take precedence. The Gemini API key and model ID can both be left blank. [Pydantic Settings source priority](https://docs.pydantic.dev/latest/concepts/pydantic_settings/#field-value-priority)

```shell
uv lock --check
uv run --locked pytest
uv run --locked ruff check .
uv run --locked ruff format --check .
```

`backend/app` contains the factory, settings, routers, and response schemas. `backend/tests` exercises the API. The next milestone adds the synthetic payment sandbox. See the [roadmap](docs/ROADMAP.md), [architecture](docs/ARCHITECTURE.md), and [agent instructions](AGENTS.md).
