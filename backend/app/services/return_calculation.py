"""Deterministic return valuation in integer satang, without database access."""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal, localcontext
from uuid import UUID

from app.services.sales_calculation import CENT, MAX_LINES, MAX_MONEY, MAX_QUANTITY

ZERO = Decimal("0.00")
MAX_CENTS = 99_999_999_999_999_999_999


@dataclass(frozen=True, slots=True)
class ReturnLineInput:
    invoice_item_id: UUID
    original_quantity: int
    original_subtotal: Decimal
    original_discount: Decimal
    original_tax: Decimal
    quantity: int
    # Sum of currently issued (not cancelled) returns for this invoice line.
    returned_quantity: int = 0
    returned_subtotal: Decimal = ZERO
    returned_discount: Decimal = ZERO
    returned_tax: Decimal = ZERO


@dataclass(frozen=True, slots=True)
class CalculatedReturnLine:
    invoice_item_id: UUID
    quantity: int
    line_subtotal: Decimal
    allocated_discount: Decimal
    allocated_tax: Decimal
    line_total: Decimal
    returned_quantity_before: int
    remaining_quantity_after: int


@dataclass(frozen=True, slots=True)
class ReturnTotals:
    subtotal: Decimal
    discount_amount: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    lines: tuple[CalculatedReturnLine, ...]


def _cents(value: Decimal, name: str) -> int:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError(f"{name} must be a finite Decimal")
    if not ZERO <= value <= MAX_MONEY:
        raise ValueError(f"{name} is outside the supported amount range")
    with localcontext() as ctx:
        ctx.prec = 50
        if value != value.quantize(CENT):
            raise ValueError(f"{name} must be accurate to satang")
        return int(value * 100)


def _money(value: int) -> Decimal:
    if not 0 <= value <= MAX_CENTS:
        raise ValueError("Return amount exceeds the supported database range")
    with localcontext() as ctx:
        ctx.prec = 50
        return (Decimal(value) / Decimal(100)).quantize(CENT)


def _check_quantity(value: int, label: str, *, allow_zero: bool = False) -> None:
    lower = 0 if allow_zero else 1
    if type(value) is not int or not lower <= value <= MAX_QUANTITY:
        raise ValueError(f"{label} must be a valid whole-number quantity")


def _prorate(remaining_cents: int, quantity: int, remaining_quantity: int) -> int:
    """Half-up rounding on nonnegative integers, exact for the final return."""
    numerator = remaining_cents * quantity
    return (2 * numerator + remaining_quantity) // (2 * remaining_quantity)


def calculate_return_line(line: ReturnLineInput) -> CalculatedReturnLine:
    if not isinstance(line.invoice_item_id, UUID):
        raise ValueError("Invoice item ID must be a UUID")
    _check_quantity(line.original_quantity, "Original quantity")
    _check_quantity(line.returned_quantity, "Returned quantity", allow_zero=True)
    _check_quantity(line.quantity, "Return quantity")
    if line.returned_quantity > line.original_quantity:
        raise ValueError("Previous returns exceed the purchased quantity")
    remaining_quantity = line.original_quantity - line.returned_quantity
    if line.quantity > remaining_quantity:
        raise ValueError("Return quantity exceeds the remaining purchased quantity")

    gross = _cents(line.original_subtotal, "Original subtotal")
    discount = _cents(line.original_discount, "Original discount")
    tax = _cents(line.original_tax, "Original VAT")
    old_gross = _cents(line.returned_subtotal, "Previously returned subtotal")
    old_discount = _cents(line.returned_discount, "Previously returned discount")
    old_tax = _cents(line.returned_tax, "Previously returned VAT")
    if discount > gross or old_discount > old_gross:
        raise ValueError("Discount exceeds subtotal")
    net = gross - discount
    old_net = old_gross - old_discount
    if net + tax > MAX_CENTS:
        raise ValueError("Original line total exceeds supported range")
    if old_net > net or old_discount > discount or old_tax > tax:
        raise ValueError("Previous credits exceed an original amount")
    if line.returned_quantity == 0 and any((old_gross, old_discount, old_tax)):
        raise ValueError("Previous credit exists without a returned quantity")

    # Allocate the remaining net (pre-VAT), discount and VAT independently.
    # Derive gross = net + discount so even very small partial credits cannot
    # produce negative net amounts due to independent gross/discount rounding.
    new_net = _prorate(net - old_net, line.quantity, remaining_quantity)
    new_discount = _prorate(discount - old_discount, line.quantity, remaining_quantity)
    new_tax = _prorate(tax - old_tax, line.quantity, remaining_quantity)

    return CalculatedReturnLine(
        invoice_item_id=line.invoice_item_id,
        quantity=line.quantity,
        line_subtotal=_money(new_net + new_discount),
        allocated_discount=_money(new_discount),
        allocated_tax=_money(new_tax),
        line_total=_money(new_net + new_tax),
        returned_quantity_before=line.returned_quantity,
        remaining_quantity_after=remaining_quantity - line.quantity,
    )


def calculate_return(lines: Sequence[ReturnLineInput]) -> ReturnTotals:
    """Value one return document using only trusted invoice/credit aggregates."""
    if not 1 <= len(lines) <= MAX_LINES:
        raise ValueError(f"A return requires between 1 and {MAX_LINES} items")
    ids = [line.invoice_item_id for line in lines]
    if len(set(ids)) != len(ids):
        raise ValueError("An invoice item may appear only once per return")
    results = tuple(calculate_return_line(line) for line in lines)

    def total(field: str) -> Decimal:
        return _money(sum(_cents(getattr(line, field), field) for line in results))

    return ReturnTotals(
        subtotal=total("line_subtotal"),
        discount_amount=total("allocated_discount"),
        tax_amount=total("allocated_tax"),
        total_amount=total("line_total"),
        lines=results,
    )
