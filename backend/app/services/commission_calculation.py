"""Read-only, invoice-level commission estimates.

The caller supplies current active return totals and payment allocations,
aggregated independently from a consistent database snapshot. A collection
estimate is cumulative for this invoice, not commission payable for a
payment-date period, nor a record of amounts paid to the salesman.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, localcontext
from typing import Literal

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
MAX_MONEY = Decimal("999999999999999999.99")
HUNDRED = Decimal("100")
InvoiceStatus = Literal["issued", "cancelled"]


@dataclass(frozen=True, slots=True)
class CommissionCalculation:
    commission_rate: Decimal
    original_total: Decimal
    original_ex_vat: Decimal
    returned_total: Decimal
    returned_ex_vat: Decimal
    adjusted_total: Decimal
    adjusted_ex_vat: Decimal
    paid_total: Decimal
    paid_ex_vat: Decimal
    outstanding_total: Decimal
    sales_commission_ex_vat: Decimal
    sales_commission_inc_vat: Decimal
    collected_commission_ex_vat: Decimal
    collected_commission_inc_vat: Decimal


def _validate_money(value: Decimal, label: str) -> None:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError(f"{label} must be a finite Decimal")
    if not ZERO <= value <= MAX_MONEY:
        raise ValueError(f"{label} is outside the supported money range")
    if value != value.quantize(CENT):
        raise ValueError(f"{label} must be accurate to satang")


def _round_money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def calculate_commission(
    *,
    original_total: Decimal,
    original_tax: Decimal,
    returned_total: Decimal,
    returned_tax: Decimal,
    paid_total: Decimal,
    commission_rate: Decimal,
    invoice_status: InvoiceStatus,
) -> CommissionCalculation:
    """Compute independent estimates using the rate stored on the invoice.

    Gross amounts include VAT after document discounts. Net amounts
    exclude VAT. Cumulative receipts are attributed proportionally to net
    and VAT using the adjusted invoice totals. Round allocated net cash
    to satang first, then round commission per invoice, half up.
    """
    if invoice_status not in ("issued", "cancelled"):
        raise ValueError("Unsupported invoice status")
    with localcontext() as ctx:
        ctx.prec = 60
        for amount, label in (
            (original_total, "Original invoice amount"),
            (original_tax, "Original invoice VAT"),
            (returned_total, "Return amount"),
            (returned_tax, "Return VAT"),
            (paid_total, "Payment allocations"),
        ):
            _validate_money(amount, label)
        if (
            not isinstance(commission_rate, Decimal)
            or not commission_rate.is_finite()
            or not ZERO <= commission_rate <= HUNDRED
            or commission_rate != commission_rate.quantize(Decimal("0.0001"))
        ):
            raise ValueError("Commission rate must be 0 to 100, up to 4 decimals")
        if original_tax > original_total:
            raise ValueError("Original VAT exceeds invoice total")
        if returned_tax > returned_total or returned_tax > original_tax:
            raise ValueError("Return VAT exceeds original VAT or return total")

        original_net = original_total - original_tax
        returned_net = returned_total - returned_tax
        if returned_net > original_net or returned_total > original_total:
            raise ValueError("Return exceeds original invoice amount")
        if invoice_status == "cancelled":
            if returned_total or paid_total:
                raise ValueError("Cancelled invoice has active returns or payments")
            adjusted = adjusted_net = ZERO
        else:
            adjusted = original_total - returned_total
            adjusted_net = original_net - returned_net
        if paid_total > adjusted:
            raise ValueError("Payment exceeds adjusted invoice amount")
        paid_net = (
            _round_money(paid_total * adjusted_net / adjusted) if adjusted else ZERO
        )

        def commission(base: Decimal) -> Decimal:
            return _round_money(base * commission_rate / HUNDRED)

        return CommissionCalculation(
            commission_rate=commission_rate,
            original_total=_round_money(original_total),
            original_ex_vat=_round_money(original_net),
            returned_total=_round_money(returned_total),
            returned_ex_vat=_round_money(returned_net),
            adjusted_total=_round_money(adjusted),
            adjusted_ex_vat=_round_money(adjusted_net),
            paid_total=_round_money(paid_total),
            paid_ex_vat=paid_net,
            outstanding_total=_round_money(adjusted - paid_total),
            sales_commission_ex_vat=commission(adjusted_net),
            sales_commission_inc_vat=commission(adjusted),
            collected_commission_ex_vat=commission(paid_net),
            collected_commission_inc_vat=commission(paid_total),
        )
