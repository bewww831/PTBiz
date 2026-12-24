"""Confirm all selected billing groups in one database transaction."""

from datetime import UTC, date, datetime
from decimal import Decimal, localcontext
from hashlib import sha256
from json import dumps
from secrets import compare_digest
from uuid import UUID, uuid4

from sqlalchemy import and_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.models.billing_batch import BillingBatch, BillingBatchItem, BillingRun
from app.models.billing_statement import (
    BillingStatement,
    BillingStatementItem,
    BillingStatementReservation,
)
from app.models.customer import Customer
from app.schemas.billing_batch import (
    BatchConfirm,
    BatchCustomer,
    BatchDetail,
    BatchItemRead,
    BatchPreview,
    BatchSummary,
    RunRead,
)
from app.schemas.billing_statement import BillingStatementPreviewRequest
from app.schemas.payment import THAILAND_TIME
from app.services.billing_batch_service import preview_batch
from app.services.billing_statement_preview_service import (
    lock_billing_invoices,
    preview_billing_statement,
)
from app.services.billing_statement_service import _apply_preview, _replace_items
from app.services.document_number_service import next_document_number


def _fingerprint(data: BatchConfirm) -> str:
    payload = data.model_dump(mode="json", exclude={"request_id"})
    ids = payload["filters"]["selected_invoice_ids"]
    if ids is not None:
        ids.sort()
    return sha256(
        dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _summary(batch: BillingBatch, run: BillingRun) -> BatchSummary:
    return BatchSummary(
        **{
            key: getattr(batch, key)
            for key in BatchSummary.model_fields
            if key not in {"billing_date", "period_start", "period_end", "confirmed_at"}
        },
        billing_date=run.billing_date,
        period_start=run.period_start,
        period_end=run.period_end,
        confirmed_at=run.confirmed_at.replace(tzinfo=UTC)
        if run.confirmed_at.tzinfo is None
        else run.confirmed_at.astimezone(UTC),
    )


def _run_read(db: Session, run: BillingRun) -> RunRead:
    batches = list(
        db.scalars(
            select(BillingBatch)
            .where(BillingBatch.run_id == run.id)
            .order_by(BillingBatch.batch_number)
        )
    )
    with localcontext() as ctx:
        ctx.prec = 60
        total = sum((b.total_amount for b in batches), Decimal("0.00"))
    return RunRead(
        id=run.id,
        request_id=run.request_id,
        scope=run.scope,
        period_start=run.period_start,
        period_end=run.period_end,
        billing_date=run.billing_date,
        confirmed_at=run.confirmed_at.replace(tzinfo=UTC)
        if run.confirmed_at.tzinfo is None
        else run.confirmed_at.astimezone(UTC),
        total_amount=total,
        batches=[_summary(b, run) for b in batches],
    )


def _existing(db: Session, data: BatchConfirm, fingerprint: str) -> RunRead | None:
    run = db.scalar(select(BillingRun).where(BillingRun.request_id == data.request_id))
    if run is None:
        return None
    # Since phase 9.8 the stored token is the confirmation request fingerprint,
    # which incorporates the reviewed preview token and optional due date.
    if not compare_digest(run.preview_token, fingerprint):
        raise ConflictError("Request ID already belongs to a different confirmation")
    return _run_read(db, run)


def _verify_preview(data: BatchConfirm, preview: BatchPreview) -> None:
    if not compare_digest(data.preview_token, preview.preview_token):
        raise ConflictError("Billing selection or balances changed; preview again")
    if not preview.invoice_count:
        raise ValueError("Select at least one outstanding invoice")


def _lock_preview(db: Session, preview: BatchPreview) -> None:
    customers = {c.customer_id for g in preview.groups for c in g.customers}
    lines = [line for g in preview.groups for c in g.customers for line in c.invoices]
    statements = {
        line.billing_statement_id for line in lines if line.billing_statement_id
    }
    # Same order as individual billing/payment operations: existing statement,
    # then customer, then invoice. Each category is locked in UUID order.
    if statements:
        found = set(
            db.scalars(
                select(BillingStatement.id)
                .where(BillingStatement.id.in_(statements))
                .order_by(BillingStatement.id)
                .with_for_update()
            )
        )
        if found != statements:
            raise ConflictError("Existing billing statement disappeared")
    found_customers = set(
        db.scalars(
            select(Customer.id)
            .where(Customer.id.in_(customers))
            .order_by(Customer.id)
            .with_for_update()
        )
    )
    if found_customers != customers:
        raise ConflictError("Selected customer disappeared")
    lock_billing_invoices(db, [line.invoice_id for line in lines])


def _issue_customer(
    db: Session,
    customer: BatchCustomer,
    data: BatchConfirm,
    now: datetime,
) -> UUID | None:
    new = [line for line in customer.invoices if line.kind == "new"]
    if not new:
        return None
    period = data.filters
    request = BillingStatementPreviewRequest(
        customer_id=customer.customer_id,
        period_start=min(period.period_start, *(line.invoice_date for line in new)),
        period_end=period.period_end,
        billing_date=period.billing_date,
        due_date=data.due_date
        or max(period.billing_date, *(line.due_date for line in new)),
        invoice_ids=[line.invoice_id for line in new],
    )
    preview = preview_billing_statement(db, request)
    expected = {
        line.invoice_id: (
            line.original_amount,
            line.returned_amount,
            line.paid_amount,
            line.outstanding_amount,
        )
        for line in new
    }
    actual = {
        item.invoice_id: (
            item.original_total_amount,
            item.total_returned_amount,
            item.total_paid_amount,
            item.outstanding_amount,
        )
        for item in preview.items
    }
    if actual != expected:
        raise ConflictError("Invoice balances changed; preview again")
    record = BillingStatement(
        request_id=uuid4(),
        status="issued",
        revision=1,
        issued_at=now,
        billing_statement_number=next_document_number(db, "BILL", period.billing_date),
    )
    _apply_preview(record, preview)
    db.add(record)
    db.flush()
    _replace_items(db, record, preview)
    db.add_all(
        [
            BillingStatementReservation(
                invoice_id=item.invoice_id, billing_statement_id=record.id
            )
            for item in preview.items
        ]
    )
    db.flush()
    return record.id


def confirm_batch(db: Session, data: BatchConfirm) -> RunRead:
    fingerprint = _fingerprint(data)
    filters = data.filters
    try:
        existing = _existing(db, data, fingerprint)
        if existing is not None:
            db.rollback()
            return existing
        if filters.billing_date > datetime.now(THAILAND_TIME).date():
            raise ValueError("Billing date cannot be in the future when issuing")
        # Claim the request ID before acquiring invoice locks. Concurrent
        # retries wait on the unique constraint and replay the committed run.
        now = datetime.now(UTC)
        run = BillingRun(
            request_id=data.request_id,
            preview_token=fingerprint,
            scope=filters.scope,
            period_start=filters.period_start,
            period_end=filters.period_end,
            billing_date=filters.billing_date,
            include_older=filters.include_older,
            confirmed_at=now,
        )
        db.add(run)
        db.flush()

        initial = preview_batch(db, filters)
        _verify_preview(data, initial)
        _lock_preview(db, initial)
        reviewed = preview_batch(db, filters)
        _verify_preview(data, reviewed)

        for group in reviewed.groups:
            snapshot = (
                None
                if group.salesman_id is None
                else {
                    "name": group.salesman_name,
                    "code": group.salesman_code,
                    "region": group.region,
                }
            )
            batch = BillingBatch(
                run_id=run.id,
                batch_number=next_document_number(db, "BAT", filters.billing_date),
                salesman_id=group.salesman_id,
                salesman_snapshot=snapshot,
                total_amount=group.total_amount,
                customer_count=group.customer_count,
                invoice_count=group.invoice_count,
            )
            db.add(batch)
            db.flush()
            for customer in group.customers:
                statement_id = _issue_customer(db, customer, data, now)
                for line in customer.invoices:
                    linked = (
                        statement_id
                        if line.kind == "new"
                        else line.billing_statement_id
                    )
                    if linked is None:
                        raise ConflictError("Missing billing statement reference")
                    db.add(
                        BillingBatchItem(
                            batch_id=batch.id,
                            invoice_id=line.invoice_id,
                            billing_statement_id=linked,
                            kind=line.kind,
                            original_amount=line.original_amount,
                            returned_amount=line.returned_amount,
                            paid_amount=line.paid_amount,
                            outstanding_amount=line.outstanding_amount,
                        )
                    )
            db.flush()
        result = _run_read(db, run)
        if result.total_amount != reviewed.total_amount:
            raise ConflictError("Billing batch total does not reconcile")
        db.commit()
        return result
    except IntegrityError as exc:
        db.rollback()
        try:
            existing = _existing(db, data, fingerprint)
            if existing is not None:
                return existing
        finally:
            db.rollback()
        raise ConflictError("Billing records conflict; preview again") from exc
    except Exception:
        db.rollback()
        raise


def get_run(db: Session, run_id: UUID) -> RunRead:
    run = db.get(BillingRun, run_id)
    if run is None:
        raise NotFoundError("Billing run not found")
    return _run_read(db, run)


def list_batches(
    db: Session,
    *,
    salesman_id: UUID | None = None,
    direct_only: bool = False,
    date_from: date | None = None,
    date_to: date | None = None,
    search: str | None = None,
    skip: int = 0,
    limit: int = 20,
) -> list[BatchSummary]:
    if salesman_id is not None and direct_only:
        raise ValueError("Choose one owner filter")
    if date_from and date_to and date_from > date_to:
        raise ValueError("Start date must not exceed end date")
    stmt = select(BillingBatch, BillingRun).join(
        BillingRun, BillingRun.id == BillingBatch.run_id
    )
    if salesman_id is not None:
        stmt = stmt.where(BillingBatch.salesman_id == salesman_id)
    if direct_only:
        stmt = stmt.where(BillingBatch.salesman_id.is_(None))
    if date_from:
        stmt = stmt.where(BillingRun.billing_date >= date_from)
    if date_to:
        stmt = stmt.where(BillingRun.billing_date <= date_to)
    if search and search.strip():
        stmt = stmt.where(
            BillingBatch.batch_number.icontains(search.strip(), autoescape=True)
        )
    stmt = (
        stmt.order_by(
            BillingRun.billing_date.desc(),
            BillingRun.confirmed_at.desc(),
            BillingBatch.id,
        )
        .offset(skip)
        .limit(limit)
    )
    return [_summary(batch, run) for batch, run in db.execute(stmt)]


def get_batch(db: Session, batch_id: UUID) -> BatchDetail:
    batch = db.get(BillingBatch, batch_id)
    if batch is None:
        raise NotFoundError("Billing batch not found")
    run = db.get(BillingRun, batch.run_id)
    rows = db.execute(
        select(BillingBatchItem, BillingStatement, BillingStatementItem)
        .join(
            BillingStatement,
            BillingStatement.id == BillingBatchItem.billing_statement_id,
        )
        .join(
            BillingStatementItem,
            and_(
                BillingStatementItem.billing_statement_id
                == BillingBatchItem.billing_statement_id,
                BillingStatementItem.invoice_id == BillingBatchItem.invoice_id,
            ),
        )
        .where(BillingBatchItem.batch_id == batch_id)
        .order_by(
            BillingStatement.customer_id,
            BillingStatementItem.invoice_date,
            BillingStatementItem.invoice_number,
            BillingBatchItem.invoice_id,
        )
    )
    items = [
        BatchItemRead(
            invoice_id=item.invoice_id,
            invoice_number=line.invoice_number,
            invoice_date=line.invoice_date,
            customer_id=statement.customer_id,
            customer_snapshot=statement.customer_snapshot,
            billing_statement_id=statement.id,
            billing_statement_number=statement.billing_statement_number,
            statement_status=statement.status,
            kind=item.kind,
            original_amount=item.original_amount,
            returned_amount=item.returned_amount,
            paid_amount=item.paid_amount,
            outstanding_amount=item.outstanding_amount,
        )
        for item, statement, line in rows
    ]
    return BatchDetail(**_summary(batch, run).model_dump(), items=items)
