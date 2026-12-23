"""Pure, deterministic THB calculations; no database or API dependencies."""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, localcontext
from typing import Literal

DiscountType = Literal["none", "amount", "percentage"]
ZERO = Decimal("0")
CENT = Decimal("0.01")
FOUR_PLACES = Decimal("0.0001")
MAX_QUANTITY = 2_147_483_647
MAX_PRICE = Decimal("99999999999999.9999")  # Numeric(18, 4)
MAX_MONEY = Decimal("999999999999999999.99")  # Numeric(20, 2)
MAX_DISCOUNT_VALUE = Decimal("9999999999999999.9999")  # Numeric(20, 4)
MAX_LINES = 1000


@dataclass(frozen=True, slots=True)
class PricedLine:
    quantity: int
    unit_price: Decimal


@dataclass(frozen=True, slots=True)
class CalculatedLine:
    quantity: int
    unit_price: Decimal
    line_subtotal: Decimal
    allocated_discount: Decimal
    allocated_tax: Decimal
    line_total: Decimal


@dataclass(frozen=True, slots=True)
class SalesTotals:
    subtotal: Decimal
    discount_type: DiscountType
    discount_value: Decimal
    discount_amount: Decimal
    vat_enabled: bool
    vat_rate: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    lines: tuple[CalculatedLine, ...]


def _validate_decimal(
    value: Decimal, maximum: Decimal, quantum: Decimal, label: str
) -> None:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError(f"{label} must be a finite Decimal")
    if value < ZERO or value > maximum:
        raise ValueError(f"{label} is outside the allowed range")
    if value != value.quantize(quantum):
        raise ValueError(f"{label} has too many decimal places")


def _money(value: Decimal) -> Decimal:
    result = value.quantize(CENT, rounding=ROUND_HALF_UP)
    if result < ZERO or result > MAX_MONEY:
        raise ValueError("Amount exceeds the supported database range")
    return result


def _allocate(amount: Decimal, weights: Sequence[Decimal]) -> list[Decimal]:
    """Largest-remainder allocation in integer satang, stable by line order."""
    cents = int(amount * 100)
    integer_weights = [int(weight * 100) for weight in weights]
    denominator = sum(integer_weights)
    if cents == 0:
        return [Decimal("0.00")] * len(weights)
    if denominator <= 0:
        raise ValueError("Cannot allocate a positive amount to zero-value lines")
    shares = []
    remainders = []
    for weight in integer_weights:
        share, remainder = divmod(cents * weight, denominator)
        shares.append(share)
        remainders.append(remainder)
    remaining = cents - sum(shares)

    # Ties go to the earlier line. No amount disappears through rounding.
    order = sorted(range(len(weights)), key=lambda i: (-remainders[i], i))
    for i in order[:remaining]:
        shares[i] += 1
    return [Decimal(share).scaleb(-2) for share in shares]


def calculate_sale(
    lines: Sequence[PricedLine],
    *,
    discount_type: DiscountType = "none",
    discount_value: Decimal = ZERO,
    vat_enabled: bool = False,
    vat_rate: Decimal = ZERO,
) -> SalesTotals:
    """Round line gross amounts, then discount, then tax on net subtotal."""
    if not 1 <= len(lines) <= MAX_LINES:
        raise ValueError(f"Provide between 1 and {MAX_LINES} lines")
    if discount_type not in ("none", "amount", "percentage"):
        raise ValueError("Invalid discount type")
    if not isinstance(vat_enabled, bool):
        raise ValueError("VAT enabled must be a boolean")

    with localcontext() as ctx:
        ctx.prec = 60
        _validate_decimal(discount_value, MAX_DISCOUNT_VALUE, FOUR_PLACES, "Discount")
        _validate_decimal(vat_rate, Decimal("100"), FOUR_PLACES, "VAT rate")
        if not vat_enabled and vat_rate != ZERO:
            raise ValueError("VAT rate must be zero when VAT is disabled")

        gross = []
        for line in lines:
            if type(line.quantity) is not int or not (
                1 <= line.quantity <= MAX_QUANTITY
            ):
                raise ValueError("Quantity must be a positive whole number")
            _validate_decimal(line.unit_price, MAX_PRICE, FOUR_PLACES, "Price")
            gross.append(_money(line.quantity * line.unit_price))

        subtotal = _money(sum(gross, ZERO))

        if discount_type == "none":
            if discount_value != ZERO:
                raise ValueError("Discount value must be zero for no discount")
            discount = Decimal("0.00")
        elif discount_type == "amount":
            _validate_decimal(discount_value, subtotal, CENT, "Fixed discount")
            discount = _money(discount_value)
        else:
            _validate_decimal(
                discount_value, Decimal("100"), FOUR_PLACES, "Discount percent"
            )
            discount = _money(subtotal * discount_value / 100)

        allocated_discounts = _allocate(discount, gross)
        net_lines = [
            amount - share
            for amount, share in zip(gross, allocated_discounts, strict=True)
        ]
        net = subtotal - discount
        tax = _money(net * vat_rate / 100) if vat_enabled else Decimal("0.00")
        allocated_taxes = _allocate(tax, net_lines)
        total = _money(net + tax)
        calculated = tuple(
            CalculatedLine(
                quantity=line.quantity,
                unit_price=line.unit_price,
                line_subtotal=amount,
                allocated_discount=disc,
                allocated_tax=tax_share,
                line_total=_money(amount - disc + tax_share),
            )
            for line, amount, disc, tax_share in zip(
                lines, gross, allocated_discounts, allocated_taxes, strict=True
            )
        )

        return SalesTotals(
            subtotal=subtotal,
            discount_type=discount_type,
            discount_value=discount_value,
            discount_amount=discount,
            vat_enabled=vat_enabled,
            vat_rate=vat_rate,
            tax_amount=tax,
            total_amount=total,
            lines=calculated,
        )
