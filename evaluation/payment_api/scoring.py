"""Private benchmark adjudication using observed payment outcomes."""

from decimal import Decimal, InvalidOperation

from backend.app.schemas.execution import PaymentObservation, TestCaseResult


def _decimal(text: str | None) -> Decimal:
    value = Decimal(text or "")
    if not value.is_finite():
        raise InvalidOperation
    return value


def _replayed(first: PaymentObservation, second: PaymentObservation) -> bool:
    return (first.source, first.destination, first.currency, _decimal(first.amount), first.key) == (
        second.source,
        second.destination,
        second.currency,
        _decimal(second.amount),
        second.key,
    ) and first.status_code == second.status_code == 201


def _idempotency(base: list[PaymentObservation], candidate: list[PaymentObservation]) -> bool:
    for index, (reference, changed) in enumerate(zip(base, candidate)):
        for prior in range(index):
            if not (_replayed(base[prior], reference) and _replayed(candidate[prior], changed)):
                continue
            if (
                reference.payment_id
                and reference.payment_id == base[prior].payment_id
                and changed.payment_id
                and changed.payment_id != candidate[prior].payment_id
                and _decimal(reference.balance_before) == _decimal(reference.balance_after)
                and _decimal(changed.balance_before) - _decimal(changed.balance_after)
                == _decimal(changed.amount)
            ):
                return True
    return False


def relevant_failure(
    scenario_id: str, reference: TestCaseResult, candidate: TestCaseResult
) -> bool:
    """Require observed behaviour specific to the seeded change within the failed test."""
    base, changes = reference.payments, candidate.payments
    try:
        if scenario_id == "payment-1":
            return _idempotency(base, changes)
        for left, right in zip(base, changes):
            if (left.key, left.currency, left.amount) != (right.key, right.currency, right.amount):
                continue
            if right.status_code != 201 or _decimal(left.balance_before) != _decimal(
                left.balance_after
            ):
                continue
            if (
                scenario_id == "payment-2"
                and left.status_code == 409
                and (
                    _decimal(right.amount) > _decimal(right.balance_before)
                    and _decimal(right.balance_after) < 0
                )
            ):
                return True
            precision = {"USD": 2, "USDC": 6}.get(right.currency)
            if (
                scenario_id == "payment-3"
                and left.status_code == 422
                and precision is not None
                and (_decimal(right.amount).as_tuple().exponent < -precision)
            ):
                return True
    except (InvalidOperation, TypeError):
        return False
    return False
