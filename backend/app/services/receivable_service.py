"""Read current invoice balances from independent return/payment aggregates."""

from dataclasses import asdict
from datetime import date, datetime
from uuid import UUID

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.models.payment import Payment, PaymentAllocation
from app.models.sales import Invoice
from app.models.sales_return import SalesReturn
from app.schemas.payment import THAILAND_TIME, ReceivableRead
from app.services.receivable_calculation import ReceivableBalance, calculate_receivable


def _statement():
    # Aggregate separately before joining. Joining both detail sets directly
    # would multiply returns by payments and inflate both totals.
    returns = (
        select(
            SalesReturn.invoice_id,
            func.sum(SalesReturn.total_amount).label("returned"),
        )
        .where(SalesReturn.status == "issued")
        .group_by(SalesReturn.invoice_id)
        .subquery()
    )
    allocations = (
        select(
            PaymentAllocation.invoice_id,
            func.sum(PaymentAllocation.amount).label("paid"),
            func.sum(
                case((Payment.customer_id != Invoice.customer_id, 1), else_=0)
            ).label("wrong_customer"),
        )
        .join(Payment, Payment.id == PaymentAllocation.payment_id)
        .join(Invoice, Invoice.id == PaymentAllocation.invoice_id)
        .where(Payment.status == "issued")
        .group_by(PaymentAllocation.invoice_id)
        .subquery()
    )
    returned = func.coalesce(returns.c.returned, 0)
    paid = func.coalesce(allocations.c.paid, 0)
    wrong = func.coalesce(allocations.c.wrong_customer, 0)
    stmt = (
        select(Invoice, returned, paid, wrong)
        .outerjoin(returns, returns.c.invoice_id == Invoice.id)
        .outerjoin(allocations, allocations.c.invoice_id == Invoice.id)
        .execution_options(populate_existing=True)
    )
    return stmt, returned, paid, wrong


def _balance(row, today: date) -> ReceivableBalance:
    invoice, returned, paid, wrong = row
    if wrong:
        raise ConflictError("Payment history contains an unrelated customer")
    try:
        return calculate_receivable(
            original_total_amount=invoice.total_amount,
            total_returned_amount=returned,
            total_paid_amount=paid,
            invoice_status=invoice.status,
            due_date=invoice.due_date,
            as_of=today,
        )
    except ValueError as exc:
        raise ConflictError(f"Invalid invoice ledger: {exc}") from exc


def _read(row, today: date) -> ReceivableRead:
    invoice = row[0]
    return ReceivableRead(
        invoice_id=invoice.id,
        invoice_number=invoice.invoice_number,
        invoice_date=invoice.invoice_date,
        due_date=invoice.due_date,
        customer_id=invoice.customer_id,
        customer_code=invoice.customer_snapshot.get("code"),
        customer_name=str(invoice.customer_snapshot.get("name") or ""),
        **asdict(_balance(row, today)),
    )


def _invoice_row(db: Session, invoice_id: UUID):
    stmt, _, _, _ = _statement()
    row = db.execute(stmt.where(Invoice.id == invoice_id)).one_or_none()
    if row is None:
        raise NotFoundError("Invoice not found")
    return row


def get_invoice_balance(db: Session, invoice_id: UUID) -> ReceivableBalance:
    return _balance(_invoice_row(db, invoice_id), datetime.now(THAILAND_TIME).date())


def get_receivable(db: Session, invoice_id: UUID) -> ReceivableRead:
    return _read(_invoice_row(db, invoice_id), datetime.now(THAILAND_TIME).date())


def get_receivables_by_ids(
    db: Session, invoice_ids: list[UUID]
) -> dict[UUID, ReceivableRead]:
    """Bulk lookup after the caller has locked the selected invoices."""
    stmt, _, _, _ = _statement()
    today = datetime.now(THAILAND_TIME).date()
    result = {
        row[0].id: _read(row, today)
        for row in db.execute(stmt.where(Invoice.id.in_(invoice_ids)))
    }
    if set(result) != set(invoice_ids):
        raise NotFoundError("One or more invoices were not found")
    return result


def list_receivables(
    db: Session,
    *,
    customer_id: UUID | None = None,
    search: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    outstanding_only: bool = True,
    overdue_only: bool = False,
    exclude_reserved: bool = False,
    skip: int = 0,
    limit: int = 100,
) -> list[ReceivableRead]:
    if date_from and date_to and date_from > date_to:
        raise ValueError("Start date cannot be after end date")
    today = datetime.now(THAILAND_TIME).date()
    stmt, returned, paid, wrong = _statement()
    stmt = stmt.where(Invoice.status == "issued")
    if customer_id is not None:
        stmt = stmt.where(Invoice.customer_id == customer_id)
    if search and search.strip():
        term = search.strip()
        stmt = stmt.where(
            or_(
                Invoice.invoice_number.icontains(term, autoescape=True),
                Invoice.customer_snapshot["name"]
                .as_string()
                .icontains(term, autoescape=True),
                Invoice.customer_snapshot["code"]
                .as_string()
                .icontains(term, autoescape=True),
            )
        )
    if date_from is not None:
        stmt = stmt.where(Invoice.invoice_date >= date_from)
    if date_to is not None:
        stmt = stmt.where(Invoice.invoice_date <= date_to)
    if exclude_reserved:
        # Only billing candidate queries opt in; ordinary receivables and
        # payment screens must still show invoices included in statements.
        from app.models.billing_statement import BillingStatementReservation

        stmt = stmt.where(
            ~select(BillingStatementReservation.invoice_id)
            .where(BillingStatementReservation.invoice_id == Invoice.id)
            .exists()
        )
    outstanding = Invoice.total_amount - returned - paid
    if outstanding_only or overdue_only:
        # Include inconsistent ledger rows so negative balances do not vanish.
        stmt = stmt.where(or_(outstanding > 0, outstanding < 0, wrong > 0))
    if overdue_only:
        stmt = stmt.where(Invoice.due_date < today)
    stmt = stmt.order_by(Invoice.due_date, Invoice.invoice_number, Invoice.id)
    return [_read(row, today) for row in db.execute(stmt.offset(skip).limit(limit))]
