# Hosted analysis with Vercel Sandbox

The dashboard stays on Vercel. FastAPI runs as a long-running process on a managed Python app host with a writable reports directory. The host calls Vercel Sandbox for test execution, so it needs Git and Python but can run without Docker. A Sandbox account and a backend host are separate requirements.

## Prepare a runner snapshot

Authenticate the Vercel Sandbox SDK against the Vercel project that will own the runner. For local setup, link that project and use its OIDC development token. For a managed backend outside Vercel, use the team's approved SDK access token and its team and project IDs. Keep those credentials on the backend. [Sandbox authentication](https://vercel.com/docs/sandbox#authentication)

From a full checkout, run:

```shell
uv sync --locked
vercel link
vercel env pull .env.vercel.local
uv run --locked --env-file .env.vercel.local python -m backend.app.qa.prepare_vercel_snapshot
```

If the SDK credentials are already in the process environment, run the snapshot command without `--env-file`.

The command creates a trusted setup sandbox and installs the locked Python 3.12 test dependency group. It prints the ID of a reusable dependency-only snapshot. The staged files are the dependency manifests. Gemini credentials, the repository checkout, evaluation labels and held-out tests stay on the host.

## Run FastAPI without a VM

Create a managed Python web service with the repository root as its working directory. Use a full checkout for the historical references, and mount persistent storage for analysis reports. Use the following build and start commands. Prepare the refs during service startup so deployment only needs the source history and a writable local Git directory.

On Render, choose **Web Service**, connect the GitHub repository, select **Python**, and leave **Root Directory** blank. Set the health check to `/api/v1/health`. Persistent disks are available with paid services. [Render FastAPI setup](https://render.com/docs/deploy-fastapi) · [Render persistent disks](https://render.com/docs/disks)

```shell
# Build
uv sync --locked

# Start
uv run --locked python -m evaluation.payment_api.prepare_scenarios && uv run --locked uvicorn backend.app.main:create_app --factory --host 0.0.0.0 --port "$PORT"
```

Render's managed checkout may be shallow and have no Git remote. For the free hosted
demo, prepare the approved fixture refs locally, then export their immutable history:

```shell
uv run --locked python -m evaluation.payment_api.prepare_scenarios
git bundle create artifacts/payment-fixtures.bundle refs/testpilot/payment-1 refs/testpilot/payment-2 refs/testpilot/payment-3
git bundle verify artifacts/payment-fixtures.bundle
```

Base64-encode the bundle and upload the encoded text as a Render secret file named
`payment-fixtures.b64`. Use `uv sync --locked` as the build command and this start command:

```shell
base64 -d /etc/secrets/payment-fixtures.b64 > /tmp/payment-fixtures.bundle && git fetch --no-tags /tmp/payment-fixtures.bundle 'refs/testpilot/*:refs/testpilot/*' && uv run --locked uvicorn backend.app.main:create_app --factory --host 0.0.0.0 --port "$PORT"
```

The bundle restores the original reference and candidate commit IDs without requiring
GitHub credentials on the service. The repository allowlist still limits model context
and execution files. On the free plan, use `reports/analyses` for reports and expect
them to be lost on service restart, redeploy, or idle spin-down.

Configure these settings on the managed backend:

| Variable | Value |
| --- | --- |
| `TESTPILOT_RUNNER` | `vercel` |
| `TESTPILOT_RUNNER_SNAPSHOT_ID` | Snapshot ID returned by the preparation command |
| `TESTPILOT_REPORTS_DIR` | A writable analyses directory on the host's persistent volume |
| `TESTPILOT_ACCESS_CODE` | A private demo code shared with invited visitors |
| `TESTPILOT_ALLOW_PUBLIC_ANALYSES` | `true` permits anyone to start an analysis without a code. Defaults to `false`. |
| `GEMINI_API_KEY` and `GEMINI_MODEL` | The backend's existing Gemini settings |
| `VERCEL_TOKEN`, `VERCEL_TEAM_ID` and `VERCEL_PROJECT_ID` | Sandbox SDK credentials if the host runs outside Vercel |

The host can serve recorded replay data from the `evaluation` directory next to the configured analyses directory. Live analyses do not require a saved benchmark. Hosted Sandbox mode requires the demo code by default. For public demonstrations, set `TESTPILOT_ALLOW_PUBLIC_ANALYSES=true` on the backend. All public visitors share the project's model and execution quotas. Visitors can check service health and open a run if they know its UUID.

### Restore recorded evaluation on a free host

After running the local replay benchmark, package only its summary and three recorded analyses:

```shell
tar -czf artifacts/evaluation-replay.tar.gz -C reports/evaluation replay/benchmark.json replay/payment-1.json replay/payment-2.json replay/payment-3.json
```

Upload the Base64-encoded archive as a Render secret file named `payment-evaluation-replay.b64`.
Insert these steps into the service start command before Uvicorn starts:

```shell
base64 -d /etc/secrets/payment-evaluation-replay.b64 > /tmp/payment-evaluation-replay.tar.gz && mkdir -p reports/evaluation && tar -xzf /tmp/payment-evaluation-replay.tar.gz -C reports/evaluation
```

This restores the saved deterministic replay dataset after restarts and idle spin-down.
The Evaluation page labels it as replay evidence. Live analyses remain separate, and
temporary live reports are still lost when the free service restarts.

## Connect the dashboard

Set `TESTPILOT_API_URL` in the Vercel frontend project to the managed backend's HTTPS origin. Set `NEXT_PUBLIC_TESTPILOT_REQUIRE_ACCESS_CODE=true` for an invited demo or `false` for a public demo with `TESTPILOT_ALLOW_PUBLIC_ANALYSES=true` on the backend. Redeploy the frontend, check `/api/testpilot/health`, then submit **Payment idempotency** from Analysis. The dashboard sends an entered code in a request header and stores only the scenario and run ID in the URL.

For a measured live benchmark, use the same runner settings and run `uv run --locked python -m evaluation.payment_api.benchmark --mode live`. The gate still compares paired results from the same test and validated fixture revisions.

## Execution boundary

Each suite gets a fresh disposable sandbox restored from the dependency snapshot. The adapter uploads approved application files, the selected tests and the report driver. It disables networking at creation, runs a fixed Python command without sudo, and applies command and session timeouts. The snapshot is built before model-generated code is introduced. The runner uses the same JUnit and coverage parser as Docker. Docker and Vercel Sandbox apply different filesystem and process limits.
