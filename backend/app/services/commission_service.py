"""Commission estimates from active issued billing statements.

One SQL statement reads the original invoice and its active return totals
together. Payments and billing statement balances are not commission bases.
No ledger entries or salesman payment records are created.
"""

from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError
from app.models.billing_statement import (
    BillingStatement,
    BillingStatementItem,
    BillingStatementReservation,
)
from app.models.sales import Invoice
from app.models.sales_return import SalesReturn
from app.schemas.commission import CommissionLine, CommissionReport
from app.services.commission_calculation import calculate_commission
from app.services.commission_report import (
    build_commission_report,
    validate_report_filters,
)


def commission_query(date_from: date, date_to: date, salesman_id: UUID | None = None):
    # Aggregate return documents before joining statement lines to invoices.
    # Multiple returns must never multiply an invoice's original sale.
    returns = (
        select(
            SalesReturn.invoice_id,
            func.sum(SalesReturn.total_amount).label("returned"),
            func.sum(SalesReturn.tax_amount).label("returned_tax"),
        )
        .where(SalesReturn.status == "issued")
        .group_by(SalesReturn.invoice_id)
        .subquery()
    )
    stmt = (
        select(
            BillingStatement,
            Invoice,
            BillingStatementReservation.invoice_id,
            func.coalesce(returns.c.returned, 0),
            func.coalesce(returns.c.returned_tax, 0),
        )
        .select_from(BillingStatement)
        .join(
            BillingStatementItem,
            BillingStatementItem.billing_statement_id == BillingStatement.id,
        )
        .join(Invoice, Invoice.id == BillingStatementItem.invoice_id)
        .outerjoin(
            BillingStatementReservation,
            and_(
                BillingStatementReservation.invoice_id == Invoice.id,
                BillingStatementReservation.billing_statement_id == BillingStatement.id,
            ),
        )
        .outerjoin(returns, returns.c.invoice_id == Invoice.id)
        .where(
            BillingStatement.status == "issued",
            BillingStatement.billing_date >= date_from,
            BillingStatement.billing_date <= date_to,
            Invoice.status == "issued",
            Invoice.salesman_id.is_not(None),
        )
    )
    if salesman_id is not None:
        stmt = stmt.where(Invoice.salesman_id == salesman_id)
    return stmt.order_by(
        BillingStatement.billing_date.desc(),
        BillingStatement.issued_at.desc(),
        BillingStatement.id,
        Invoice.invoice_date.desc(),
        Invoice.id,
    ).execution_options(populate_existing=True, yield_per=200)


def _line(row) -> CommissionLine:
    statement, invoice, reserved_id, returned, returned_tax = row
    if reserved_id != invoice.id:
        raise ConflictError("Issued billing statement is missing its invoice claim")
    if invoice.customer_id != statement.customer_id:
        raise ConflictError("Statement contains an unrelated customer invoice")
    salesman = invoice.salesman_snapshot
    if not salesman or not salesman.get("name"):
        raise ConflictError("Invoice is missing its salesman snapshot")
    if not statement.billing_statement_number:
        raise ConflictError("Issued statement has no document number")
    try:
        amounts = calculate_commission(
            original_total=invoice.total_amount,
            original_tax=invoice.tax_amount,
            returned_total=Decimal(returned),
            returned_tax=Decimal(returned_tax),
            # Payment amounts do not affect net-sales commission.
            paid_total=Decimal("0"),
            commission_rate=invoice.commission_rate,
            invoice_status=invoice.status,
        )
    except ValueError as exc:
        raise ConflictError(f"Invalid invoice commission amounts: {exc}") from exc

    return CommissionLine(
        billing_statement_id=statement.id,
        billing_statement_number=statement.billing_statement_number,
        billing_date=statement.billing_date,
        invoice_id=invoice.id,
        invoice_number=invoice.invoice_number,
        invoice_date=invoice.invoice_date,
        customer_code=invoice.customer_snapshot.get("code"),
        customer_name=str(invoice.customer_snapshot.get("name") or ""),
        salesman_id=invoice.salesman_id,
        salesman_code=salesman.get("code"),
        salesman_name=salesman["name"],
        salesman_region=salesman.get("region"),
        commission_rate=amounts.commission_rate,
        original_sales_ex_vat=amounts.original_ex_vat,
        returned_sales_ex_vat=amounts.returned_ex_vat,
        net_sales_ex_vat=amounts.adjusted_ex_vat,
        commission_amount=amounts.sales_commission_ex_vat,
    )


def get_commission_report(
    db: Session,
    *,
    date_from: date,
    date_to: date,
    salesman_id: UUID | None = None,
    skip: int = 0,
    limit: int = 100,
) -> CommissionReport:
    """Current results, grouped by billing date (inclusive), not payment date.

    The caller is responsible for ending its read transaction. The report
    can change if a statement/return is cancelled or a return is issued.
    """
    validate_report_filters(date_from, date_to, skip, limit)
    calculated_at = datetime.now(UTC)
    rows = db.execute(commission_query(date_from, date_to, salesman_id))
    try:
        return build_commission_report(
            (_line(row) for row in rows),
            date_from=date_from,
            date_to=date_to,
            salesman_id=salesman_id,
            calculated_at=calculated_at,
            skip=skip,
            limit=limit,
        )
    except ValueError as exc:
        raise ConflictError(f"Invalid commission report: {exc}") from exc
    finally:
        rows.close()
