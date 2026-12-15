from decimal import Decimal
from threading import Lock
from uuid import UUID, uuid4

from fastapi import HTTPException

from .models import Currency, Payment, PaymentCreate, Wallet, WalletCreate

CURRENCY_UNIT = {Currency.USD: Decimal("0.01"), Currency.USDC: Decimal("0.000001")}


def currency_amount(amount: Decimal, currency: Currency) -> Decimal:
    unit = CURRENCY_UNIT[currency]
    if amount.as_tuple().exponent < unit.as_tuple().exponent:
        raise HTTPException(status_code=422, detail=f"excess precision for {currency}")
    return amount.quantize(unit)


class Ledger:
    def __init__(self) -> None:
        self._wallets: dict[UUID, Wallet] = {}
        self._payments: dict[UUID, Payment] = {}
        self._requests: dict[str, tuple[PaymentCreate, Payment]] = {}
        self._lock = Lock()

    def create_wallet(self, request: WalletCreate) -> Wallet:
        wallet = Wallet(
            id=uuid4(),
            currency=request.currency,
            balance=currency_amount(request.initial_balance, request.currency),
        )
        with self._lock:
            self._wallets[wallet.id] = wallet
        return wallet

    def _get_wallet(self, wallet_id: UUID) -> Wallet:
        wallet = self._wallets.get(wallet_id)
        if wallet is None:
            raise HTTPException(status_code=404, detail="wallet not found")
        return wallet

    def get_wallet(self, wallet_id: UUID) -> Wallet:
        with self._lock:
            return self._get_wallet(wallet_id)

    def get_payment(self, payment_id: UUID) -> Payment:
        with self._lock:
            payment = self._payments.get(payment_id)
            if payment is None:
                raise HTTPException(status_code=404, detail="payment not found")
            return payment

    def transfer(self, request: PaymentCreate, key: str) -> Payment:
        amount = currency_amount(request.amount, request.currency)
        with self._lock:
            previous = self._requests.get(key)
            if previous is not None:
                previous_request, previous_payment = previous
                if previous_request != request:
                    raise HTTPException(status_code=409, detail="idempotency key already used")
                return previous_payment

            source = self._get_wallet(request.source_wallet_id)
            destination = self._get_wallet(request.destination_wallet_id)
            if source.id == destination.id:
                raise HTTPException(status_code=422, detail="wallets must be distinct")
            if source.currency != request.currency or destination.currency != request.currency:
                raise HTTPException(status_code=409, detail="currency mismatch")
            if source.balance < amount:
                raise HTTPException(status_code=409, detail="insufficient funds")

            payment = Payment(
                id=uuid4(),
                source_wallet_id=source.id,
                destination_wallet_id=destination.id,
                currency=request.currency,
                amount=amount,
            )
            self._wallets[source.id] = source.model_copy(
                update={"balance": source.balance - amount}
            )
            self._wallets[destination.id] = destination.model_copy(
                update={"balance": destination.balance + amount}
            )
            self._payments[payment.id] = payment
            self._requests[key] = (request, payment)
            return payment
