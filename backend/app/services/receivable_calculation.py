"""Pure receivable calculations in exact satang.

Callers must supply totals from active (issued) return documents and
active payment allocations only, from a consistent database snapshot.
The date argument determines overdue status; it does not reconstruct
historical ledger balances. No money or data is changed by this module.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from typing import Literal

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
MAX_MONEY = Decimal("999999999999999999.99")
InvoiceStatus = Literal["issued", "cancelled"]
ReceivableStatus = Literal[
    "unpaid", "partially_paid", "paid", "fully_credited", "no_balance", "cancelled"
]


@dataclass(frozen=True, slots=True)
class ReceivableBalance:
    invoice_status: InvoiceStatus
    original_total_amount: Decimal
    total_returned_amount: Decimal
    adjusted_invoice_amount: Decimal
    total_paid_amount: Decimal
    outstanding_amount: Decimal
    payment_status: ReceivableStatus
    is_overdue: bool


def _cents(value: Decimal, label: str) -> int:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError(f"{label} must be a finite Decimal")
    if value < ZERO or value > MAX_MONEY:
        raise ValueError(f"{label} is outside the supported money range")
    with localcontext() as ctx:
        ctx.prec = 50
        if value != value.quantize(CENT):
            raise ValueError(f"{label} must be accurate to satang")
        return int(value * 100)


def _money(cents: int) -> Decimal:
    with localcontext() as ctx:
        ctx.prec = 50
        return (Decimal(cents) / Decimal(100)).quantize(CENT)


def calculate_receivable(
    *,
    original_total_amount: Decimal,
    total_returned_amount: Decimal,
    total_paid_amount: Decimal,
    invoice_status: InvoiceStatus,
    due_date: date,
    as_of: date,
) -> ReceivableBalance:
    """Compute the current invoice balance, without silently hiding errors."""
    if invoice_status not in ("issued", "cancelled"):
        raise ValueError("Unsupported invoice status")
    if type(due_date) is not date or type(as_of) is not date:
        raise ValueError("Due date and evaluation date must be calendar dates")

    original = _cents(original_total_amount, "Original invoice amount")
    returned = _cents(total_returned_amount, "Active return credits")
    paid = _cents(total_paid_amount, "Active payment allocations")

    if returned > original:
        raise ValueError("Return credits exceed the original invoice amount")
    if invoice_status == "cancelled":
        if returned or paid:
            raise ValueError("Cancelled invoice has active returns or payments")
        adjusted = outstanding = 0
        status: ReceivableStatus = "cancelled"
    else:
        adjusted = original - returned
        if paid > adjusted:
            raise ValueError("Payments exceed the adjusted invoice amount")
        outstanding = adjusted - paid
        if original == 0:
            status = "no_balance"
        elif adjusted == 0:
            status = "fully_credited"
        elif outstanding == 0:
            status = "paid"
        elif paid > 0:
            status = "partially_paid"
        else:
            status = "unpaid"

    return ReceivableBalance(
        invoice_status=invoice_status,
        original_total_amount=_money(original),
        total_returned_amount=_money(returned),
        adjusted_invoice_amount=_money(adjusted),
        total_paid_amount=_money(paid),
        outstanding_amount=_money(outstanding),
        payment_status=status,
        is_overdue=outstanding > 0 and as_of > due_date,
    )


def calculate_allocation_remaining(
    balance: ReceivableBalance, amount: Decimal
) -> Decimal:
    """Validate one proposed invoice allocation and return its new balance."""
    if balance.invoice_status != "issued":
        raise ValueError("Only issued invoices can receive payments")
    allocation = _cents(amount, "Payment allocation")
    if allocation == 0:
        raise ValueError("Payment allocation must be positive")
    outstanding = _cents(balance.outstanding_amount, "Outstanding balance")
    if allocation > outstanding:
        raise ValueError("Payment allocation exceeds the outstanding balance")
    return _money(outstanding - allocation)


def validate_additional_return(balance: ReceivableBalance, amount: Decimal) -> None:
    """Reject return credits that would require a refund/unallocated credit.

    This guard must be called under the same invoice row lock used by
    return creation and payment allocation. A zero-valued return can
    still be valid; item quantity validation is handled independently.
    """
    if balance.invoice_status != "issued":
        raise ValueError("Only issued invoices can receive returns")
    credit = _cents(amount, "Additional return credit")
    outstanding = _cents(balance.outstanding_amount, "Outstanding balance")
    if credit > outstanding:
        raise ValueError(
            "Return credit exceeds the outstanding balance; "
            "refund or customer credit handling is required"
        )
