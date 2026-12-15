# TestPilot

TestPilot is an independent portfolio proof of concept for AI-assisted quality engineering in financial payment systems. The project is motivated by the AI-Native QA Automation Engineer role at BVNK and uses public payment-domain concepts. TestPilot has no affiliation with BVNK and uses its own simulated payment service. [BVNK public documentation](https://docs.bvnk.com/)

## Demonstration

The planned demo introduces an idempotency regression that allows two debits when a client retries a payment with the same key. Baseline tests pass on the changed revision. TestPilot reads the Git diff and payment requirements, identifies the missing retry scenario, and uses Gemini to generate a Pytest test. The same generated test runs in Docker against both revisions. It should pass on the known-good revision and fail on the changed revision with evidence of the duplicate debit. TestPilot uses the run evidence to investigate the failure and emits a JSON report and a CI gate result.

## Scope and status

Step 0 defines the project, architecture, and delivery plan. The demo results above are acceptance criteria. Measurements will come from actual test runs.

- Backend and workflow use Python 3.12, uv, FastAPI, Pydantic, HTTPX, LangGraph, and Gemini through the Google Gen AI SDK.
- Verification uses Pytest, Coverage.py, restricted Docker execution, and GitHub Actions. Hypothesis or Faker can support synthetic cases where useful.
- Reports are stored locally as JSON and presented in a Next.js, React, TypeScript, and Tailwind CSS dashboard.
- PostgreSQL, pgvector, Redis, Celery, authentication, Kubernetes, AWS deployment, billing, multi-tenancy, and GitHub App installation are deferred. Playwright, k6, and advanced self-healing are optional once the core demo works.

The next milestone establishes the Python workspace, API health endpoint, typed run contracts, and basic checks. See the [roadmap](docs/ROADMAP.md), [architecture](docs/ARCHITECTURE.md), and [agent instructions](AGENTS.md).
