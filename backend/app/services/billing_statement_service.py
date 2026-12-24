"""Transactional drafts and confirmed billing statements.

A statement only groups invoice receivables. No invoice or payment is
created/modified here. All mutations commit once or roll back entirely.
"""

from dataclasses import asdict
from datetime import UTC, datetime
from secrets import compare_digest
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.models.billing_statement import (
    BillingStatement,
    BillingStatementItem,
    BillingStatementReservation,
)
from app.schemas.billing_statement import (
    BillingStatementCreate,
    BillingStatementFullRead,
    BillingStatementIssue,
    BillingStatementItemRead,
    BillingStatementItemSnapshot,
    BillingStatementPreview,
    BillingStatementPreviewRequest,
    BillingStatementUpdate,
)
from app.schemas.payment import THAILAND_TIME
from app.services.billing_statement_calculation import (
    collection_position,
    preview_fingerprint,
)
from app.services.billing_statement_preview_service import preview_billing_statement
from app.services.document_number_service import next_document_number
from app.services.receivable_service import get_receivables_by_ids

FORM_FIELDS = (
    "customer_id",
    "period_start",
    "period_end",
    "billing_date",
    "due_date",
    "notes",
    "payment_instructions",
)


def lock_statement(db: Session, statement_id: UUID) -> BillingStatement:
    # Statement -> customer -> invoices (UUID order). No other existing
    # financial service needs to lock a billing statement.
    record = db.scalar(
        select(BillingStatement)
        .where(BillingStatement.id == statement_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if record is None:
        raise NotFoundError("Billing statement not found")
    return record


def statement_items(db: Session, statement_id: UUID) -> list[BillingStatementItem]:
    return list(
        db.scalars(
            select(BillingStatementItem)
            .where(BillingStatementItem.billing_statement_id == statement_id)
            .order_by(BillingStatementItem.line_number)
        ).all()
    )


def read_statement(db: Session, record: BillingStatement) -> BillingStatementFullRead:
    """Caller locks the statement for coherent header and item reads."""
    rows = statement_items(db, record.id)
    if not rows:
        raise ConflictError("Billing statement has no invoice items")
    live = (
        {}
        if record.status == "cancelled"
        else get_receivables_by_ids(db, [row.invoice_id for row in rows])
    )
    if any(row.customer_id != record.customer_id for row in live.values()):
        raise ConflictError("Billing statement contains unrelated customer invoices")

    items = [
        BillingStatementItemRead.model_validate(row).model_copy(
            update={"current_balance": live.get(row.invoice_id)}
        )
        for row in rows
    ]
    position = collection_position(
        status=record.status,
        saved_amounts={row.invoice_id: row.outstanding_amount for row in rows},
        current_amounts={key: value.outstanding_amount for key, value in live.items()},
        due_date=record.due_date,
        today=datetime.now(THAILAND_TIME).date(),
    )
    values = {
        key: getattr(record, key)
        for key in BillingStatementFullRead.model_fields
        if key
        not in {
            "items",
            "collection_status",
            "current_outstanding_amount",
            "is_overdue",
        }
    }
    return BillingStatementFullRead(**values, **asdict(position), items=items)


def get_billing_statement(db: Session, statement_id: UUID) -> BillingStatementFullRead:
    return read_statement(db, lock_statement(db, statement_id))


def _draft_request(
    record: BillingStatement, rows: list[BillingStatementItem]
) -> BillingStatementPreviewRequest:
    return BillingStatementPreviewRequest(
        **{key: getattr(record, key) for key in FORM_FIELDS},
        invoice_ids=[row.invoice_id for row in rows],
    )


def _saved_fingerprint(
    record: BillingStatement, rows: list[BillingStatementItem]
) -> str:
    """Verify a retried issue against the original issued snapshot."""
    preview = BillingStatementPreview(
        **_draft_request(record, rows).model_dump(),
        customer_snapshot=record.customer_snapshot,
        company_snapshot=record.company_snapshot,
        total_amount=record.total_amount,
        items=[
            BillingStatementItemSnapshot(
                **{
                    key: getattr(row, key)
                    for key in BillingStatementItemSnapshot.model_fields
                }
            )
            for row in rows
        ],
        preview_token="0" * 64,
    )
    return preview_fingerprint(preview)


def _check_token(token: str, preview: BillingStatementPreview) -> None:
    if not compare_digest(token, preview.preview_token):
        raise ConflictError("Invoice balances or details changed; preview again")


def _require_draft(record: BillingStatement, revision: int) -> None:
    if record.status != "draft":
        raise ConflictError("Only draft billing statements may be edited or issued")
    if record.revision != revision:
        raise ConflictError("This draft was changed; reload before continuing")
    if record.revision >= 2_147_483_647:
        raise ConflictError("Billing statement revision limit reached")


def _apply_preview(record: BillingStatement, preview: BillingStatementPreview) -> None:
    for field in FORM_FIELDS:
        setattr(record, field, getattr(preview, field))
    record.customer_snapshot = preview.customer_snapshot
    record.company_snapshot = preview.company_snapshot
    record.total_amount = preview.total_amount


def _replace_items(
    db: Session, record: BillingStatement, preview: BillingStatementPreview
) -> None:
    # Only drafts have their lines replaced. Delete and flush first to
    # avoid transient conflicts with unique invoice/line-number constraints.
    db.execute(
        delete(BillingStatementItem).where(
            BillingStatementItem.billing_statement_id == record.id
        )
    )
    db.flush()
    db.add_all(
        [
            BillingStatementItem(billing_statement_id=record.id, **item.model_dump())
            for item in preview.items
        ]
    )
    db.flush()


def _existing_request(db: Session, request_id: UUID) -> BillingStatement | None:
    return db.scalar(
        select(BillingStatement)
        .where(BillingStatement.request_id == request_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def _replay_create(
    db: Session, record: BillingStatement, data: BillingStatementCreate
) -> BillingStatementFullRead:
    if any(getattr(record, key) != getattr(data, key) for key in FORM_FIELDS):
        raise ConflictError("Request ID already belongs to another billing draft")
    if {row.invoice_id for row in statement_items(db, record.id)} != set(
        data.invoice_ids
    ):
        raise ConflictError("Request ID already belongs to another billing draft")
    return read_statement(db, record)


def create_billing_statement(
    db: Session, data: BillingStatementCreate
) -> BillingStatementFullRead:
    try:
        existing = _existing_request(db, data.request_id)
        if existing is not None:
            result = _replay_create(db, existing, data)
            db.commit()
            return result
        preview = preview_billing_statement(db, data)
        _check_token(data.preview_token, preview)
        record = BillingStatement(
            request_id=data.request_id, status="draft", revision=1
        )
        _apply_preview(record, preview)
        db.add(record)
        db.flush()
        _replace_items(db, record, preview)
        result = read_statement(db, record)
        db.commit()
        return result
    except IntegrityError as exc:
        db.rollback()
        try:
            existing = _existing_request(db, data.request_id)
            if existing is not None:
                return _replay_create(db, existing, data)
        finally:
            db.rollback()
        raise ConflictError("Billing draft conflicts with existing data") from exc
    except Exception:
        db.rollback()
        raise


def update_billing_statement(
    db: Session, statement_id: UUID, data: BillingStatementUpdate
) -> BillingStatementFullRead:
    try:
        record = lock_statement(db, statement_id)
        _require_draft(record, data.expected_revision)
        preview = preview_billing_statement(db, data)
        _check_token(data.preview_token, preview)
        _apply_preview(record, preview)
        record.revision += 1
        _replace_items(db, record, preview)
        result = read_statement(db, record)
        db.commit()
        return result
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "Billing draft update conflicts with existing data"
        ) from exc
    except Exception:
        db.rollback()
        raise


def preview_saved_billing_statement(
    db: Session, statement_id: UUID
) -> BillingStatementPreview:
    record = lock_statement(db, statement_id)
    if record.status != "draft":
        raise ConflictError("Only draft billing statements may be previewed for issue")
    return preview_billing_statement(
        db, _draft_request(record, statement_items(db, record.id))
    )


def issue_billing_statement(
    db: Session, statement_id: UUID, data: BillingStatementIssue
) -> BillingStatementFullRead:
    try:
        record = lock_statement(db, statement_id)
        rows = statement_items(db, record.id)
        if (
            record.status == "issued"
            and record.revision == data.expected_revision + 1
            and compare_digest(data.preview_token, _saved_fingerprint(record, rows))
        ):
            result = read_statement(db, record)
            db.commit()
            return result
        _require_draft(record, data.expected_revision)
        if record.billing_date > datetime.now(THAILAND_TIME).date():
            raise ValueError("Billing date cannot be in the future when issuing")
        preview = preview_billing_statement(db, _draft_request(record, rows))
        _check_token(data.preview_token, preview)
        _apply_preview(record, preview)
        _replace_items(db, record, preview)
        record.billing_statement_number = next_document_number(
            db, "BILL", record.billing_date
        )
        record.status = "issued"
        record.issued_at = datetime.now(UTC)
        record.revision += 1
        db.flush()
        db.add_all(
            [
                BillingStatementReservation(
                    invoice_id=item.invoice_id, billing_statement_id=record.id
                )
                for item in preview.items
            ]
        )
        db.flush()
        result = read_statement(db, record)
        db.commit()
        return result
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "An invoice is already billed or the issue conflicts"
        ) from exc
    except Exception:
        db.rollback()
        raise
