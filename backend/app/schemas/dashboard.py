"""Management dashboard response; all monetary values are Decimal."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel

ZERO = Decimal("0.00")


class SalesTotals(BaseModel):
    sales: Decimal = ZERO
    returns: Decimal = ZERO
    net_sales: Decimal = ZERO
    invoice_count: int = 0
    return_count: int = 0


class TrendRow(SalesTotals):
    period: date


class SalesmanRow(SalesTotals):
    salesman_id: UUID | None
    name: str
    region: str | None = None


class ProductRow(BaseModel):
    product_id: UUID
    code: str | None
    name: str
    net_sales: Decimal = ZERO


class DashboardSummary(BaseModel):
    date_from: date
    date_to: date
    calculated_at: datetime
    balance_as_of: date
    trend_granularity: str
    totals: SalesTotals
    payments_received: Decimal
    payment_count: int
    outstanding: Decimal
    overdue: Decimal
    outstanding_invoice_count: int
    overdue_invoice_count: int
    commission: Decimal
    pending_legacy_count: int
    trend: list[TrendRow]
    salesmen: list[SalesmanRow]
    top_products: list[ProductRow]
