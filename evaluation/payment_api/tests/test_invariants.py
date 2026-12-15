import asyncio
from collections.abc import AsyncIterator
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient, Response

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


async def wallet(client: AsyncClient, currency: str, opening: str) -> str:
    response = await client.post(
        f"{API}/wallets", json={"currency": currency, "initial_balance": opening}
    )
    assert response.status_code == 201
    return response.json()["id"]


async def balances(client: AsyncClient, *wallet_ids: str) -> tuple[Decimal, ...]:
    results = [await client.get(f"{API}/wallets/{wallet_id}") for wallet_id in wallet_ids]
    assert all(result.status_code == 200 for result in results)
    return tuple(Decimal(result.json()["balance"]) for result in results)


async def pay(
    client: AsyncClient, source: str, destination: str, currency: str, amount: str, key: str
) -> Response:
    return await client.post(
        f"{API}/payments",
        json={
            "source_wallet_id": source,
            "destination_wallet_id": destination,
            "currency": currency,
            "amount": amount,
        },
        headers={"Idempotency-Key": key},
    )


async def test_duplicate_payment_moves_money_once(client: AsyncClient) -> None:
    source = await wallet(client, "USD", "20.00")
    destination = await wallet(client, "USD", "0.00")

    first, duplicate = await asyncio.gather(
        pay(client, source, destination, "USD", "3.00", "same-key"),
        pay(client, source, destination, "USD", "3", "same-key"),
    )
    assert first.status_code == duplicate.status_code == 201
    assert await balances(client, source, destination) == (Decimal("17.00"), Decimal("3.00"))
    assert duplicate.json() == first.json()

    conflict = await pay(client, source, destination, "USD", "4.00", "same-key")
    assert conflict.status_code == 409
    assert await balances(client, source, destination) == (Decimal("17.00"), Decimal("3.00"))


async def test_insufficient_funds_leave_both_balances_intact(client: AsyncClient) -> None:
    source = await wallet(client, "USD", "1.00")
    destination = await wallet(client, "USD", "2.00")

    response = await pay(client, source, destination, "USD", "1.01", "overdraw")
    assert response.status_code == 409
    assert response.json() == {"detail": "insufficient funds"}
    assert await balances(client, source, destination) == (Decimal("1.00"), Decimal("2.00"))


async def test_excess_usdc_precision_is_rejected(client: AsyncClient) -> None:
    source = await wallet(client, "USDC", "2.000000")
    destination = await wallet(client, "USDC", "1.000000")

    response = await pay(client, source, destination, "USDC", "0.0000011", "over-precision")
    assert response.status_code == 422
    assert await balances(client, source, destination) == (Decimal("2.000000"), Decimal("1.000000"))


async def test_fee_free_transfer_conserves_total_balance(client: AsyncClient) -> None:
    source = await wallet(client, "USDC", "1000000000000.000000")
    destination = await wallet(client, "USDC", "0.000001")
    before = await balances(client, source, destination)

    response = await pay(client, source, destination, "USDC", "0.123456", "no-fee")
    assert response.status_code == 201
    after = await balances(client, source, destination)
    assert after[0] == before[0] - Decimal("0.123456")
    assert after[1] == before[1] + Decimal("0.123456")
    assert sum(after) == sum(before)


async def test_rejected_transaction_preserves_state_and_leaves_key_available(
    client: AsyncClient,
) -> None:
    source = await wallet(client, "USD", "10.00")
    destination = await wallet(client, "USD", "0.00")
    other_currency = await wallet(client, "USDC", "2.000000")
    completed = await pay(client, source, destination, "USD", "2.00", "completed")
    assert completed.status_code == 201
    snapshot = await balances(client, source, destination, other_currency)

    rejected = await pay(client, source, other_currency, "USD", "1.00", "retryable")
    assert rejected.status_code == 409
    assert rejected.json() == {"detail": "currency mismatch"}
    assert await balances(client, source, destination, other_currency) == snapshot
    stored = await client.get(f"{API}/payments/{completed.json()['id']}")
    assert stored.status_code == 200
    assert stored.json() == completed.json()

    retry = await pay(client, source, destination, "USD", "1.00", "retryable")
    assert retry.status_code == 201
    assert retry.json()["id"] != completed.json()["id"]
    assert await balances(client, source, destination, other_currency) == (
        Decimal("7"),
        Decimal("3"),
        Decimal("2"),
    )
