# TestPilot

TestPilot is an AI-assisted QA prototype that checks whether code changes introduce payment bugs that existing tests miss.

A payment retry can return a successful response and still debit a wallet twice. TestPilot checks the payment ID and wallet balances alongside the HTTP response.

## How it works

TestPilot uses Gemini to review code changes against documented requirements and generate Pytest tests. It runs the same checks on the reference and changed versions, then compares the results. A regression blocks the change only when a matching test passes on the reference and fails an assertion on the changed version. Incomplete evidence goes to review.

The demo uses simulated payments to explore duplicate transfers, insufficient funds and currency precision.

[Try the demo](https://testpilot-kcj4.vercel.app/) | [Run locally](docs/DASHBOARD.md) | [Payment rules](demo_apps/payment_api/requirements.md)
