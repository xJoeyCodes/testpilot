# TestPilot dashboard

The dashboard runs a Next.js App Router frontend with strict TypeScript, React and Tailwind CSS. The design uses a warm neutral canvas, white panels, near-black actions, and an orange accent for navigation and progress. Chrome inspection of the live BVNK homepage confirmed the warm canvas, near-black headings and tightly tracked 600-weight titles. TestPilot uses the observed canvas #F1EFEB and heading colour #141413 at dashboard scale, with text #353432, white surfaces and restrained orange #FF671B. Plus Jakarta Sans and Geist Mono are served locally through Fontsource. [BVNK homepage](https://www.bvnk.com/)

## Start the demo

From the repository root, install the backend and prepare the three local payment revisions.

```shell
uv sync --locked
uv run --locked python evaluation/payment_api/prepare_scenarios.py
uv run --locked uvicorn backend.app.main:create_app --factory --host 127.0.0.1 --port 8000
```

In a second terminal, start the dashboard.

```shell
cd frontend
npm ci
npm run dev
```

Open `http://localhost:3000`. Windows PowerShell can run `npm.cmd` if its execution policy blocks `npm.ps1`. To change the backend origin, set `TESTPILOT_API_URL` in `frontend/.env.local` using `frontend/.env.example`.

## Demonstration paths

- Overview lists the scenarios returned by FastAPI. Choose a scenario, then use **Run analysis**. The analysis URL retains the scenario and run ID so a reload can resume polling or reopen results.
- Analysis displays the workflow trace, risk assessment, test plan, generated source, test execution and gate evidence as the backend provides them. The browser requests status updates until a terminal state, retries transient connection errors and cancels requests when leaving the view.
- Evaluation reads the local benchmark summaries and links to the corresponding saved runs. Seeded fixtures describe the scope of the benchmark. Deterministic replay and previously recorded live AI runs have explicit labels.

Live analysis requires the configured Gemini model and a working restricted Docker runner. The dashboard can also inspect a benchmark produced locally with the replay command. [AI workflow setup](AI-WORKFLOW.md) · [Evaluation methodology](EVALUATION.md)

```shell
uv run --locked python -m evaluation.payment_api.benchmark --mode replay
```

Run that command from the repository root. Refresh Evaluation after it writes the reports under `reports/evaluation/replay/`.

## Integration and checks

For a hosted dashboard with a managed test runner, see [Vercel Sandbox setup](VERCEL-SANDBOX.md).

The browser communicates with a same-origin Next.js route that forwards the dashboard's API allowlist to FastAPI. FastAPI exposes read-only views of the saved benchmark and its runs, plus the existing deterministic decision for a completed analysis. Gate logic remains in Python. The proxy configuration is server-only.

Run these from `frontend/`.

```shell
npm run lint
npm run typecheck
npm run build
npm run start
```

With both servers running, install a Playwright browser with `npx playwright install chromium` and run `npm run test:e2e`. The suite can use an existing browser through `TESTPILOT_CHROME`. Set `TESTPILOT_FRONTEND_URL` if the frontend uses a different address. The recorded-evidence test uses the local replay report when available.
