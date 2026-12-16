# Evaluation and quality gates

Run from a full Git checkout with the locked environment.

```shell
uv sync --locked
uv run --locked python -m evaluation.payment_api.verify
uv run --locked python -m evaluation.payment_api.benchmark --mode replay
uv run --locked python -m backend.app.qa.quality reports/evaluation/replay/payment-1.json
uv run --locked python -m backend.app.qa.quality reports/evaluation/replay/payment-1.json --format json
```

For live evaluation, configure `GEMINI_API_KEY` and `GEMINI_MODEL`, then build the restricted image with the Dockerfile before running the live benchmark. [Docker runner setup](CODE-INTELLIGENCE.md)

```shell
docker build -f docker/payment-runner/Dockerfile -t testpilot-payment-runner:step3 .
uv run --locked python -m evaluation.payment_api.benchmark --mode live
```

## Method

1. Reconstruct the three neutral candidate refs from the original reference and pinned regression patches. Run the same tracked baseline on both revisions for each pair, even if model planning is unavailable.
2. Run the same LangGraph workflow in both modes. Live mode uses Gemini and the restricted Docker runner. Replay mode supplies a checked-in plan and test through a deterministic model double. Replay executes that exact reviewed code and the pinned fixture in temporary local directories and rejects any different test source.
3. Validate the generated suite and match test identities across the two revisions. Count a valid test when it passes on the reference and either passes or fails an assertion on the candidate. Invalid counts cover rejected source, collection and test errors, and tests failing on the correct reference. A false positive is a reference test failure. Skips or missing execution remain unassessed.
4. Count a generated detection only when the same test passes on the reference, fails an assertion on the candidate, and its HTTP observations exhibit the relevant seeded change. The private scorer checks duplicate debit after a replay, accepted overdraft, or acceptance of excessive precision against the correct response. Baseline detections require a matched assertion failure on the isolated candidate. Each scenario contributes at most one detection to each arm. The combined arm credits detections from either suite.
5. Record assessed scenarios and detected defects for each arm. Rates use the three scenarios as denominator and are unavailable until all three are assessed for that arm. Test validity and false-positive counts use the final generated attempt. Earlier attempts and their results remain in the raw analysis files. Execution time sums baseline and generated runs, including retries. Wall time also includes orchestration and model latency. Coverage is line coverage per execution. Token totals use the usage values returned by the provider, with missing measurements represented by null.

The benchmark JSON and one analysis JSON per scenario are stored under `reports/evaluation/<mode>/`. Each analysis includes ordered workflow traces with stage, status, duration and diagnostics, plus the origin of the run. Held-out tests, defect labels and adjudication logic stay inside the evaluator. The three cases share one synthetic application and one hand-selected reference. Replay fixtures deliberately cover the seeded changes. These results describe this small benchmark only.

## Measured results

One fresh deterministic replay on 16 December 2026 assessed all three scenarios. The default app passed all 3 baseline and 5 held-out checks. Each candidate passed all 3 baseline checks and failed exactly its intended held-out case. Each replay test passed on the reference and failed a relevant assertion on the candidate.

| Scenario | Baseline detected | With replay test | Gate | Wall time | Suite execution | Replay line coverage, ref / candidate |
| --- | --- | --- | --- | ---: | ---: | ---: |
| payment-1 · Duplicate debit | No | Yes | BLOCK | 72.297 s | 66.187 s | 88.4% / 88.3% |
| payment-2 · Insufficient funds | No | Yes | BLOCK | 84.672 s | 78.999 s | 81.8% / 86.6% |
| payment-3 · USDC precision | No | Yes | BLOCK | 72.812 s | 63.062 s | 75.2% / 86.6% |

The baseline found **0/3** defects. Baseline plus reviewed replay tests found **3/3**. There were **3 valid**, **0 invalid** and **0 unassessed** additional tests, with **0 reference false positives**. The three runs took 229.781 seconds of wall time and 208.248 seconds of suite execution. Baseline candidate line coverage was 91.7%, 91.6% and 91.6%. Coverage describes what lines executed. A test can cover the payment path while missing the retry, overdraft or precision assertion that exposes a change.

For payment-1, the reference source balance moved from USD 20.00 to 17.75 on the first transfer and stayed at 17.75 on retry. The candidate moved from 20.00 to 17.75 and then to 15.50. The replay test failed on the second payment ID and the recorded balance observations established the second debit. The same run produced `BLOCK` in the dashboard and CLI. [Captured execution evidence](images/execution.png)

Gemini configuration and Docker were unavailable on the verification machine. Actual submissions terminated with `REVIEW` for missing Gemini settings, and a restricted-runner smoke call reported the missing Docker CLI as an infrastructure error. Live token usage, model latency and live detection rates are unavailable. Replay executes reviewed test cases through a deterministic model double, so its detection rate reflects those cases on this fixture. [Evaluation screenshot](images/evaluation.png)

## Gate decisions

| Decision | Exit | Evidence |
| --- | --- | --- |
| PASS | 0 | Both suites completed on both revisions with valid tests and no verified regression |
| BLOCK | 1 | A matched test passed on the reference and failed a candidate assertion |
| REVIEW | 2 | Missing or contradictory evidence, invalid tests, or unresolved errors |

The CLI uses execution records and checks the recorded generated code against the plan. The model's diagnosis has no influence on its decision. Benchmark adjudication additionally requires a seed-specific observation to count a generated detection and can mark an unclassified assertion difference for review. Older records without assertion evidence can require a fresh run.

GitHub Actions runs the backend tests, payment fixture controls and deterministic replay. The demonstration expects the CLI to return BLOCK for each seeded candidate. The workflow uploads replay evidence with its provenance and uses read-only repository permissions. Live runs use an explicitly configured local invocation. [GitHub Actions security reference](https://docs.github.com/en/actions/reference/security/secure-use)
