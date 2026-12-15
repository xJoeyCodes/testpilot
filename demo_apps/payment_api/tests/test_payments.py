from collections.abc import AsyncIterator
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient

from demo_apps.payment_api.app.main import create_app

pytestmark = pytest.mark.anyio
API = "/api/v1"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    async with AsyncClient(
        transport=ASGITransport(app=create_app()), base_url="http://test"
    ) as client:
        yield client


async def test_health(client: AsyncClient) -> None:
    response = await client.get(f"{API}/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.parametrize(
    "currency,opening,amount,remaining",
    [("USD", "10.00", "2.50", "7.50"), ("USDC", "1.000000", "0.123456", "0.876544")],
)
async def test_wallets_and_completed_payment(
    client: AsyncClient, currency: str, opening: str, amount: str, remaining: str
) -> None:
    debit = await client.post(
        f"{API}/wallets", json={"currency": currency, "initial_balance": opening}
    )
    credit = await client.post(f"{API}/wallets", json={"currency": currency})
    assert debit.status_code == credit.status_code == 201
    source = debit.json()
    destination = credit.json()
    assert UUID(source["id"]) != UUID(destination["id"])
    assert source["balance"] == opening

    response = await client.post(
        f"{API}/payments",
        json={
            "source_wallet_id": source["id"],
            "destination_wallet_id": destination["id"],
            "currency": currency,
            "amount": amount,
        },
        headers={"Idempotency-Key": "ordinary-transfer"},
    )
    assert response.status_code == 201
    payment = response.json()
    assert payment["status"] == "completed"
    assert payment["amount"] == amount
    saved = await client.get(f"{API}/payments/{payment['id']}")
    assert saved.status_code == 200
    assert saved.json() == payment

    for wallet, balance in ((source, remaining), (destination, amount)):
        result = await client.get(f"{API}/wallets/{wallet['id']}")
        assert result.status_code == 200
        assert result.json() == {"id": wallet["id"], "currency": currency, "balance": balance}
