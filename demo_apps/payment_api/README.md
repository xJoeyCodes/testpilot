# Simulated Payment API

This local simulation uses synthetic USD and USDC and in-memory state. It is a single-process test fixture with no real accounts, external integrations, or durable ledger.

From the repository root:

```shell
uv sync --locked
uv run --locked uvicorn demo_apps.payment_api.app.main:create_app --factory --port 8001
uv run --locked pytest demo_apps/payment_api/tests
```

Swagger UI is available at `http://127.0.0.1:8001/docs`.

| Endpoint | Purpose |
| --- | --- |
| `POST /api/v1/wallets` | Create a synthetic wallet with a currency and optional opening balance |
| `GET /api/v1/wallets/{wallet_id}` | Read the current wallet balance |
| `POST /api/v1/payments` | Transfer funds using `Idempotency-Key` |
| `GET /api/v1/payments/{payment_id}` | Read the completed payment |
| `GET /api/v1/health` | Check service liveness |

Send opening balances and amounts as decimal strings, such as `"12.50"` for USD or `"0.123456"` for USDC. Decimal arithmetic and explicit scale checks preserve exact amounts. A per-instance lock makes the idempotency lookup, debit, credit, and payment recording one operation with respect to other requests. Restarting the app resets the ledger. See the [financial requirements](requirements.md) for the full contract.
