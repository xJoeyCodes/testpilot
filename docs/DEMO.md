# Three-minute technical demonstration

Use **Payment idempotency**. A client can retry a payment after losing a response. A second debit can look successful to the client and slip past an ordinary transfer test.

## Prepare

From a full clone:

```powershell
uv sync --locked
uv run --locked python evaluation/payment_api/prepare_scenarios.py
uv run --locked python -m evaluation.payment_api.verify
uv run --locked python -m evaluation.payment_api.benchmark --mode replay
uv run --locked uvicorn backend.app.main:create_app --factory --host 127.0.0.1 --port 8000
```

In a second terminal:

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

Open the [overview](http://127.0.0.1:3000), the [recorded idempotency analysis](http://127.0.0.1:3000/analysis?recorded=replay&scenario=payment-1), and the [evaluation](http://127.0.0.1:3000/evaluation). For a live run, configure `GEMINI_API_KEY` and `GEMINI_MODEL` in the backend environment and build `testpilot-payment-runner:step3`. Rehearse live execution before relying on it in a recording. [Live workflow setup](AI-WORKFLOW.md)

## Walkthrough

| Time | What to show |
| --- | --- |
| 0:00–0:25 | Explain why a retry can move money twice despite a successful HTTP response. Show the three approved scenarios on Overview. |
| 0:25–0:50 | Open the [payment requirements](../demo_apps/payment_api/requirements.md). Explain why matching retries must return the original payment and preserve balances. |
| 0:50–1:15 | Show the code diff and the ordinary transfer baseline. The candidate omits the original-payment lookup. The baseline passed on both revisions. |
| 1:15–2:00 | Follow the workflow trace in the saved replay. Explain Git and AST excerpts, requirement citations, test validation and paired execution. If a live run was rehearsed successfully, submit it and show its actual stage. |
| 2:00–2:30 | Open **Generated tests** and **Execution**. Show the replay test's payment IDs and balance checks, the reference source balance of USD 17.75 after the retry and the candidate balance of USD 15.50. Open the failing assertion and show the `BLOCK` gate. The replay investigation is explicitly inconclusive. |
| 2:30–3:00 | Open Evaluation. The baseline found 0 of 3 seeded regressions and the baseline plus replay tests found 3 of 3. Explain that these are selected cases with reviewed replay inputs. Close with live-model variability and the limits of local Docker isolation. |

Run these from the repository root to show the change and decision:

```powershell
git diff 522dc4af96fccac8614ddf306265fc872518b9c0 refs/testpilot/payment-1 -- demo_apps/payment_api/app/ledger.py
uv run --locked python -m backend.app.qa.quality reports/evaluation/replay/payment-1.json
```

The expected CLI exit is `1` for the verified replay regression. Live submissions on the verification machine reached `REVIEW` at planning because Gemini settings were blank. Docker was unavailable on this machine.

## Fallback during recording

- For model or Docker unavailability, keep the **Deterministic replay** label visible and show the paired evidence in the saved run.
- If live analysis is slow, show the stage it has reached and switch to the labelled saved replay for detail.
- If the frontend loses its backend connection, use the local CLI report and the [captured dashboard](images/analysis.png). Retry after the service is healthy.

[Generated Python](images/generated-tests.png) · [Expanded execution evidence](images/execution.png) · [Benchmark overview](images/evaluation.png)
