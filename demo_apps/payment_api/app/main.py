from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, FastAPI, Header

from .ledger import Ledger
from .models import Payment, PaymentCreate, Wallet, WalletCreate


def create_app() -> FastAPI:
    ledger = Ledger()
    app = FastAPI(title="Simulated Payment API")
    router = APIRouter(prefix="/api/v1")

    @router.post("/wallets", status_code=201)
    def create_wallet(request: WalletCreate) -> Wallet:
        return ledger.create_wallet(request)

    @router.get("/wallets/{wallet_id}")
    def get_wallet(wallet_id: UUID) -> Wallet:
        return ledger.get_wallet(wallet_id)

    @router.post("/payments", status_code=201)
    def create_payment(
        request: PaymentCreate,
        idempotency_key: Annotated[
            str, Header(alias="Idempotency-Key", max_length=128, pattern=r"\S")
        ],
    ) -> Payment:
        return ledger.transfer(request, idempotency_key)

    @router.get("/payments/{payment_id}")
    def get_payment(payment_id: UUID) -> Payment:
        return ledger.get_payment(payment_id)

    @router.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(router)
    return app
