"""Pure signed sales movement aggregation, independent of billing/payment data."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, localcontext
from uuid import UUID

from app.schemas.dashboard import ProductRow, SalesmanRow, SalesTotals, TrendRow


@dataclass(frozen=True)
class SalesMovement:
    day: date
    amount: Decimal
    is_return: bool
    salesman_id: UUID | None
    name: str
    region: str | None = None


@dataclass(frozen=True)
class ProductMovement:
    product_id: UUID
    code: str | None
    name: str
    amount: Decimal


def validate_period(start: date, end: date) -> None:
    if start > end or (end - start).days > 365:
        raise ValueError("Select a valid date range of at most 366 days.")


def _add(row: SalesTotals, movement: SalesMovement) -> None:
    if movement.amount < 0:
        raise ValueError("Document net amount cannot be negative")
    if movement.is_return:
        row.returns += movement.amount
        row.return_count += 1
    else:
        row.sales += movement.amount
        row.invoice_count += 1
    row.net_sales = row.sales - row.returns


def aggregate_sales(
    start: date, end: date, movements: Iterable[SalesMovement]
) -> tuple[SalesTotals, list[TrendRow], list[SalesmanRow], str]:
    validate_period(start, end)
    daily = (end - start).days < 62

    def bucket(day: date) -> date:
        return day if daily else day.replace(day=1)

    trend: dict[date, TrendRow] = {}
    for offset in range((end - start).days + 1):
        period = bucket(start + timedelta(days=offset))
        trend.setdefault(period, TrendRow(period=period))
    totals = SalesTotals()
    salesmen: dict[UUID | None, SalesmanRow] = {}
    labels: dict[UUID | None, date] = {}
    with localcontext() as ctx:
        ctx.prec = 60
        for movement in movements:
            if not start <= movement.day <= end:
                raise ValueError("Sales movement outside requested period")
            key = movement.salesman_id
            row = salesmen.setdefault(
                key, SalesmanRow(salesman_id=key, name=movement.name)
            )
            if key not in labels or movement.day >= labels[key]:
                labels[key] = movement.day
                row.name = movement.name
                row.region = movement.region
            for target in (totals, trend[bucket(movement.day)], row):
                _add(target, movement)
    return (
        totals,
        list(trend.values()),
        sorted(
            salesmen.values(), key=lambda r: (-r.net_sales, r.name, str(r.salesman_id))
        ),
        "day" if daily else "month",
    )


def rank_products(movements: Iterable[ProductMovement]) -> list[ProductRow]:
    products: dict[UUID, ProductRow] = {}
    with localcontext() as ctx:
        ctx.prec = 60
        for movement in movements:
            row = products.setdefault(
                movement.product_id,
                ProductRow(
                    product_id=movement.product_id,
                    code=movement.code,
                    name=movement.name,
                ),
            )
            row.net_sales += movement.amount
            row.name, row.code = movement.name, movement.code
    return sorted(
        products.values(), key=lambda r: (-r.net_sales, r.name, str(r.product_id))
    )[:10]
