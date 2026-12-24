"""Read-only batch candidate search using PTBiz's existing receivable query."""

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.models.billing_statement import BillingStatement, BillingStatementReservation
from app.models.sales import Invoice
from app.models.salesman import Salesman
from app.schemas.billing_batch import BatchFilters, BatchPreview
from app.services.billing_batch_preview import build_batch_preview
from app.services.receivable_service import _statement


def batch_query(filters: BatchFilters):
    stmt, _, _, _ = _statement()
    reservation = BillingStatementReservation
    stmt = (
        stmt.outerjoin_from(Invoice, reservation, reservation.invoice_id == Invoice.id)
        .outerjoin_from(
            reservation,
            BillingStatement,
            BillingStatement.id == reservation.billing_statement_id,
        )
        .add_columns(reservation.billing_statement_id, BillingStatement)
        .where(
            Invoice.status == "issued",
            Invoice.invoice_date <= min(filters.period_end, filters.billing_date),
        )
    )
    if not filters.include_older:
        stmt = stmt.where(Invoice.invoice_date >= filters.period_start)
    if filters.scope == "salesman":
        stmt = stmt.where(Invoice.salesman_id == filters.salesman_id)
    elif filters.scope == "direct":
        stmt = stmt.where(Invoice.salesman_id.is_(None))
    elif filters.scope == "all_salesmen":
        stmt = stmt.where(Invoice.salesman_id.is_not(None))
    if filters.selected_invoice_ids is not None:
        stmt = stmt.where(Invoice.id.in_(filters.selected_invoice_ids))
    return stmt.order_by(
        Invoice.invoice_date.desc(), Invoice.issued_at.desc(), Invoice.id
    ).execution_options(yield_per=200)


def preview_batch(db: Session, filters: BatchFilters) -> BatchPreview:
    if filters.salesman_id and db.get(Salesman, filters.salesman_id) is None:
        raise NotFoundError("Salesman not found")
    rows = db.execute(batch_query(filters))
    try:
        return build_batch_preview(filters, rows, datetime.now(UTC))
    except ValueError as exc:
        raise ConflictError(str(exc)) from exc
    finally:
        rows.close()
