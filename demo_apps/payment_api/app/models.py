import re
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

MAX_AMOUNT = Decimal("1000000000000")


class Currency(StrEnum):
    USD = "USD"
    USDC = "USDC"


def require_decimal_string(value: object) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", value):
        raise ValueError("amounts must be plain decimal strings")
    return value


MoneyInput = Annotated[Decimal, BeforeValidator(require_decimal_string, json_schema_input_type=str)]


class WalletCreate(BaseModel):
    currency: Currency
    initial_balance: MoneyInput = Field(default=Decimal("0"), ge=0, le=MAX_AMOUNT)


class Wallet(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: UUID
    currency: Currency
    balance: Decimal


class PaymentCreate(BaseModel):
    source_wallet_id: UUID
    destination_wallet_id: UUID
    currency: Currency
    amount: MoneyInput = Field(gt=0, le=MAX_AMOUNT)


class Payment(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: UUID
    source_wallet_id: UUID
    destination_wallet_id: UUID
    currency: Currency
    amount: Decimal
    status: Literal["completed"] = "completed"
