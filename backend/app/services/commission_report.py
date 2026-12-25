"""Pure report aggregation; totals cover the entire filtered report."""

from collections.abc import Iterable
from datetime import date, datetime
from decimal import localcontext
from uuid import UUID

from app.schemas.commission import (
    CommissionLine,
    CommissionReport,
    CommissionTotals,
    SalesmanCommissionSummary,
)

AMOUNTS = (
    "original_sales_ex_vat",
    "returned_sales_ex_vat",
    "net_sales_ex_vat",
    "commission_amount",
)


def validate_report_filters(
    date_from: date, date_to: date, skip: int, limit: int
) -> None:
    if date_from > date_to:
        raise ValueError("Start date cannot be after end date")
    if skip < 0 or not 1 <= limit <= 500:
        raise ValueError("Invalid commission report pagination")


def _add(totals: CommissionTotals, line: CommissionLine) -> None:
    totals.invoice_count += 1
    for name in AMOUNTS:
        setattr(totals, name, getattr(totals, name) + getattr(line, name))


def build_commission_report(
    lines: Iterable[CommissionLine],
    *,
    date_from: date,
    date_to: date,
    salesman_id: UUID | None,
    calculated_at: datetime,
    skip: int,
    limit: int,
) -> CommissionReport:
    """Input rows ordered newest billing date first.

    Group by immutable salesman identity, not display name or region. The
    summary label comes from the first (newest) included invoice snapshot.
    Detail rows retain every individual snapshot. Pagination never changes
    the overall or salesman totals.
    """
    validate_report_filters(date_from, date_to, skip, limit)
    totals = CommissionTotals()
    salesmen: dict[UUID, SalesmanCommissionSummary] = {}
    page: list[CommissionLine] = []
    seen: set[str | UUID] = set()
    with localcontext() as ctx:
        ctx.prec = 60
        for line in lines:
            identity = line.event_key or line.invoice_id
            if identity in seen:
                raise ValueError("Invoice appears more than once in commission report")
            seen.add(identity)
            if not date_from <= line.billing_date <= date_to:
                raise ValueError("Commission line outside billing date range")
            if salesman_id is not None and line.salesman_id != salesman_id:
                raise ValueError("Commission line has incorrect salesman")
            if skip <= totals.invoice_count < skip + limit:
                page.append(line)
            summary = salesmen.get(line.salesman_id)
            if summary is None:
                summary = SalesmanCommissionSummary(
                    salesman_id=line.salesman_id,
                    salesman_code=line.salesman_code,
                    salesman_name=line.salesman_name,
                    salesman_region=line.salesman_region,
                )
                salesmen[line.salesman_id] = summary
            _add(summary, line)
            _add(totals, line)
    return CommissionReport(
        date_from=date_from,
        date_to=date_to,
        salesman_id=salesman_id,
        calculated_at=calculated_at,
        totals=totals,
        salesmen=sorted(
            salesmen.values(),
            key=lambda x: (x.salesman_name.casefold(), str(x.salesman_id)),
        ),
        lines=page,
        skip=skip,
        limit=limit,
        has_more=totals.invoice_count > skip + limit,
    )
