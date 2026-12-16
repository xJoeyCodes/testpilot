# TestPilot

TestPilot is a local AI-assisted QA prototype that turns payment code changes into test plans, paired test execution, and evidence-based quality decisions.

![TestPilot showing the recorded payment idempotency regression and BLOCK decision](docs/images/analysis.png)

## Why this exists

Existing tests reflect the failures the team has already anticipated. A change can preserve the ordinary transfer flow and still debit a wallet twice on retry. TestPilot explores whether a model can propose the missing checks from the code and payment requirements, then uses the same tests on a reference and candidate to determine what actually changed. It was built to explore AI-native QA in payments, a problem relevant to BVNK's engineering work.

## How it works

```mermaid
flowchart LR
    UI[Next.js dashboard] --> API[FastAPI]
    API --> Graph[LangGraph workflow]
    Git[Approved payment revisions] --> Graph
    Graph --> Gemini[Gemini structured planning, generation and triage]
    Graph --> Docker[Restricted Pytest runner]
    Docker --> Gate[Paired evidence and deterministic gate]
    Gate --> Reports[Local JSON reports]
    Reports --> API
    Replay[Deterministic replay benchmark] --> Graph
```

Git and Python AST provide a bounded diff, requirements, source and baseline excerpts. Gemini proposes risks and Pytest cases. Pydantic and AST checks validate model output, then the restricted runner collects paired JUnit, coverage and assertion evidence. The investigator cites evidence and states uncertainty. The deterministic gate yields `PASS`, `BLOCK` or `REVIEW`. Replay uses a model double and reviewed test source to exercise the same graph.

The backend uses Python 3.12, FastAPI, uv, LangGraph and the Google Gen AI SDK. Next.js, React, TypeScript and Tailwind CSS serve the dashboard. Pytest, Coverage.py and GitHub Actions cover verification. [Architecture](docs/ARCHITECTURE.md) · [Engineering decisions](docs/ENGINEERING.md)

## What the demo found

A measured deterministic replay covered three changes to one synthetic service. Each baseline suite passed on both revisions and missed its seeded regression. One replay test per scenario passed on the reference and failed on the candidate with a relevant observation.

| Scenario | What changed | Baseline | With replay test |
| --- | --- | --- | --- |
| Payment idempotency | A matching retry debits twice | Missed | Detected |
| Insufficient funds | A transfer can overdraw a wallet | Missed | Detected |
| USDC precision | A seventh fractional digit is accepted | Missed | Detected |

The baseline found **0/3** and the baseline plus replay tests found **3/3**. All three replay tests were valid and there were zero reference false positives. The run used reviewed inputs and measured no live Gemini results. [Method and measurements](docs/EVALUATION.md) · [Execution evidence](docs/images/execution.png)

## Run locally

Install Git, Python 3.12, uv and Node 20.9 or newer. Clone with full history so the preparation script can access the pinned reference and patches. From PowerShell:

```powershell
git clone https://github.com/xJoeyCodes/testpilot.git
cd testpilot
uv sync --locked
uv run --locked python evaluation/payment_api/prepare_scenarios.py
uv run --locked python -m evaluation.payment_api.benchmark --mode replay
uv run --locked uvicorn backend.app.main:create_app --factory --host 127.0.0.1 --port 8000
```

In a second terminal from the repository root:

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

Open the [dashboard](http://127.0.0.1:3000), choose **Evaluation**, and open **Payment idempotency**. Use **Generated tests** and **Execution** to inspect the paired evidence. Alternate frontend or backend addresses can be configured in the dashboard's local env file. [Three-minute walkthrough](docs/DEMO.md) · [Dashboard setup](docs/DASHBOARD.md)

For live analysis, copy `.env.example` to `.env`, set `GEMINI_API_KEY` and `GEMINI_MODEL` to values available to your account, and build the Linux Docker image before starting the backend. Select a scenario in Analysis and click **Run analysis**.

```powershell
docker build -f docker/payment-runner/Dockerfile -t testpilot-payment-runner:step3 .
uv run --locked python -m evaluation.payment_api.benchmark --mode live
```

The standalone payment service is optional and can be started on port 8002 with `uv run --locked uvicorn demo_apps.payment_api.app.main:create_app --factory --port 8002`. [API contract](demo_apps/payment_api/requirements.md) · [Live workflow setup](docs/AI-WORKFLOW.md)

## Checks

```powershell
uv run --locked pytest backend/tests demo_apps/payment_api/tests evaluation/payment_api/tests
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked python -m evaluation.payment_api.verify
uv run --locked python -m backend.app.qa.quality reports/evaluation/replay/payment-1.json
```

The replay regression produces CLI exit `1`. From `frontend/`, run `npm.cmd run lint`, `npm.cmd run typecheck` and `npm.cmd run build`. With both services running and a Playwright browser installed, run `npm.cmd run test:e2e`. [Browser check setup](docs/DASHBOARD.md#integration-and-checks)

## Boundaries

The service is a local engineering proof of concept with an in-memory synthetic ledger and JSON reports. The Docker runner provides limited local isolation. A production deployment would require stronger isolation, access controls, durable scheduling and a substantially broader evaluation. Future work could add a GitHub App and independent scenario datasets.

TestPilot was developed independently of BVNK and Mastercard. [Interview notes](docs/INTERVIEW_NOTES.md) · [Final verification](docs/VERIFICATION.md)
