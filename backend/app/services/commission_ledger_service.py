"""Commission report and one-time explicit opening balance review."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError
from app.models.billing_batch import BillingBatch, BillingBatchItem, BillingRun
from app.models.commission_ledger import commission_baselines as b
from app.models.commission_ledger import commission_entries as e
from app.models.sales import Invoice
from app.schemas.commission import BaselineReview, CommissionLine, LegacyBaseline
from app.services.commission_report import (
    build_commission_report,
    validate_report_filters,
)

ZERO = Decimal(0)


def ledger_line(entry, invoice, posting_date, batch_number):
    if not invoice.salesman_id or not invoice.salesman_snapshot:
        raise ConflictError("Commission invoice missing salesman snapshot")
    delta = entry["net_delta"]
    is_return = entry["event_type"] in ("return", "return_cancel")
    snap = invoice.salesman_snapshot
    customer = invoice.customer_snapshot
    return CommissionLine(
        event_key=entry["event_key"],
        event_type=entry["event_type"],
        batch_number=batch_number,
        billing_statement_id=None,
        billing_statement_number=None,
        billing_date=posting_date,
        invoice_id=invoice.id,
        invoice_number=invoice.invoice_number,
        invoice_date=invoice.invoice_date,
        customer_id=invoice.customer_id,
        customer_code=customer.get("code"),
        customer_name=customer.get("name") or "",
        salesman_id=invoice.salesman_id,
        salesman_code=snap.get("code"),
        salesman_name=snap.get("name") or str(invoice.salesman_id),
        salesman_region=snap.get("region"),
        commission_rate=entry["rate"],
        original_sales_ex_vat=ZERO if is_return else delta,
        returned_sales_ex_vat=-delta if is_return else ZERO,
        net_sales_ex_vat=delta,
        commission_amount=entry["commission_delta"],
    )


def ledger_query(date_from, date_to, salesman_id=None):
    # Link to the earliest confirmed batch for reference only. This is not
    # the posting date or commission base, and later batches cannot duplicate it.
    first_batch = (
        sa.select(BillingBatch.batch_number)
        .join(BillingBatchItem, BillingBatchItem.batch_id == BillingBatch.id)
        .join(BillingRun, BillingRun.id == BillingBatch.run_id)
        .where(
            BillingBatchItem.invoice_id == Invoice.id,
            BillingBatch.salesman_id == Invoice.salesman_id,
        )
        .order_by(BillingRun.confirmed_at, BillingBatch.id)
        .limit(1)
        .correlate(Invoice)
        .scalar_subquery()
    )
    review_date = sa.cast(sa.func.timezone("Asia/Bangkok", b.c.reviewed_at), sa.Date)
    posting = sa.case(
        (b.c.reviewed_at.is_not(None), sa.func.greatest(e.c.event_date, review_date)),
        else_=e.c.event_date,
    )
    stmt = (
        sa.select(
            *e.c,
            Invoice,
            posting.label("posting_date"),
            first_batch.label("batch_number"),
        )
        .select_from(e)
        .join(Invoice, Invoice.id == e.c.invoice_id)
        .outerjoin(b, b.c.invoice_id == e.c.invoice_id)
        .where(sa.or_(b.c.invoice_id.is_(None), b.c.decision.is_not(None)))
        .where(sa.or_(e.c.event_type != "legacy", b.c.decision == "include"))
        .where(posting >= date_from, posting <= date_to)
        .order_by(posting.desc(), e.c.event_key)
        .execution_options(yield_per=200)
    )
    if salesman_id:
        stmt = stmt.where(Invoice.salesman_id == salesman_id)
    return stmt


def ledger_report(db, *, date_from, date_to, salesman_id=None, skip=0, limit=100):
    validate_report_filters(date_from, date_to, skip, limit)
    pending = (
        sa.select(sa.func.count())
        .select_from(b)
        .join(Invoice, Invoice.id == b.c.invoice_id)
        .where(b.c.decision.is_(None))
    )
    if salesman_id:
        pending = pending.where(Invoice.salesman_id == salesman_id)
    pending_count = db.scalar(pending)
    rows = db.execute(ledger_query(date_from, date_to, salesman_id))
    try:
        result = build_commission_report(
            (
                ledger_line(
                    row._mapping, row.Invoice, row.posting_date, row.batch_number
                )
                for row in rows
            ),
            date_from=date_from,
            date_to=date_to,
            salesman_id=salesman_id,
            calculated_at=datetime.now(UTC),
            skip=skip,
            limit=limit,
        )
        return result.model_copy(
            update={
                "basis": "permanent_invoice_ledger_ex_vat",
                "pending_legacy_count": pending_count,
            }
        )
    finally:
        rows.close()


def list_pending(db: Session, skip=0, limit=100):
    adjustment = (
        sa.select(sa.func.coalesce(sa.func.sum(e.c.commission_delta), 0))
        .where(e.c.invoice_id == b.c.invoice_id, e.c.event_type != "legacy")
        .correlate(b)
        .scalar_subquery()
    )
    rows = db.execute(
        sa.select(
            Invoice, e.c.net_delta, e.c.commission_delta, adjustment.label("adjustment")
        )
        .select_from(b)
        .join(Invoice, Invoice.id == b.c.invoice_id)
        .join(e, sa.and_(e.c.invoice_id == b.c.invoice_id, e.c.event_type == "legacy"))
        .where(b.c.decision.is_(None))
        .order_by(Invoice.invoice_date, Invoice.id)
        .offset(skip)
        .limit(limit)
    )
    return [
        LegacyBaseline(
            invoice_id=i.id,
            invoice_number=i.invoice_number,
            invoice_date=i.invoice_date,
            customer_name=i.customer_snapshot.get("name") or "",
            salesman_name=(i.salesman_snapshot or {}).get("name") or "",
            opening_net=net,
            opening_commission=commission,
            pending_adjustment=adj,
        )
        for i, net, commission, adj in rows
    ]


def review_baseline(db: Session, invoice_id: UUID, data: BaselineReview):
    # No bulk or implicit adoption. A decision can be made only once.
    result = db.execute(
        sa.update(b)
        .where(b.c.invoice_id == invoice_id, b.c.decision.is_(None))
        .values(decision=data.decision, reviewed_at=sa.func.now())
    )
    if result.rowcount != 1:
        db.rollback()
        raise ConflictError("Baseline missing or already reviewed")
    db.commit()
