"""Read statement summaries and live collection status without ledger changes."""

from dataclasses import asdict
from datetime import date, datetime
from itertools import groupby
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError
from app.models.billing_statement import BillingStatement, BillingStatementItem
from app.models.sales import Invoice
from app.schemas.billing_statement import (
    BillingCollectionStatus,
    BillingStatementItemSnapshot,
    BillingStatementRead,
    validate_snapshot_total,
)
from app.schemas.payment import THAILAND_TIME
from app.services.billing_statement_calculation import collection_position
from app.services.receivable_calculation import calculate_receivable
from app.services.receivable_service import _statement


def list_billing_statements(
    db: Session,
    *,
    customer_id: UUID | None = None,
    search: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    status: BillingCollectionStatus | None = None,
    overdue_only: bool = False,
    skip: int = 0,
    limit: int = 100,
) -> list[BillingStatementRead]:
    if date_from and date_to and date_from > date_to:
        raise ValueError("Start date cannot be after end date")
    if skip < 0 or not 1 <= limit <= 500:
        raise ValueError("Invalid billing statement pagination")

    today = datetime.now(THAILAND_TIME).date()
    # Reuse the same independent payment and return aggregates as
    # Receivables. One SELECT gives a coherent statement/ledger snapshot.
    ledger, returned, paid, wrong = _statement()
    balances = ledger.with_only_columns(
        Invoice.id.label("invoice_id"),
        Invoice.customer_id.label("customer_id"),
        Invoice.status.label("invoice_status"),
        Invoice.total_amount.label("original"),
        Invoice.due_date.label("due_date"),
        returned.label("returned"),
        paid.label("paid"),
        wrong.label("wrong_customer"),
    ).subquery()
    stmt = (
        select(
            BillingStatement,
            BillingStatementItem,
            balances.c.customer_id,
            balances.c.invoice_status,
            balances.c.original,
            balances.c.due_date,
            balances.c.returned,
            balances.c.paid,
            balances.c.wrong_customer,
        )
        .select_from(BillingStatement)
        .outerjoin(
            BillingStatementItem,
            BillingStatementItem.billing_statement_id == BillingStatement.id,
        )
        .outerjoin(balances, balances.c.invoice_id == BillingStatementItem.invoice_id)
    )

    if customer_id is not None:
        stmt = stmt.where(BillingStatement.customer_id == customer_id)
    if search and search.strip():
        term = search.strip()
        stmt = stmt.where(
            or_(
                BillingStatement.billing_statement_number.icontains(
                    term, autoescape=True
                ),
                BillingStatement.customer_snapshot["name"]
                .as_string()
                .icontains(term, autoescape=True),
                BillingStatement.customer_snapshot["code"]
                .as_string()
                .icontains(term, autoescape=True),
            )
        )
    if date_from:
        stmt = stmt.where(BillingStatement.billing_date >= date_from)
    if date_to:
        stmt = stmt.where(BillingStatement.billing_date <= date_to)
    if status is not None:
        physical_status = status if status in ("draft", "cancelled") else "issued"
        stmt = stmt.where(BillingStatement.status == physical_status)
    if overdue_only:
        stmt = stmt.where(
            BillingStatement.status == "issued", BillingStatement.due_date < today
        )

    # Apply pagination AFTER deriving dynamic payment status. A streaming
    # query avoids materializing the whole history or doing N+1 invoice reads.
    stmt = stmt.order_by(
        BillingStatement.billing_date.desc(),
        BillingStatement.created_at.desc(),
        BillingStatement.id.desc(),
        BillingStatementItem.line_number,
    ).execution_options(yield_per=200, populate_existing=True)

    output = []
    matched = 0
    result = db.execute(stmt)
    try:
        for _, group in groupby(result, key=lambda row: row[0].id):
            rows = list(group)
            record = rows[0][0]
            saved = {}
            current = {}
            items = []
            for row in rows:
                item = row[1]
                if item is None:
                    raise ConflictError("Billing statement has no invoice items")
                items.append(
                    BillingStatementItemSnapshot.model_validate(
                        item, from_attributes=True
                    )
                )
                saved[item.invoice_id] = item.outstanding_amount
                if record.status == "cancelled":
                    continue
                if row[2] != record.customer_id or row[8]:
                    raise ConflictError(
                        "Billing statement contains an invalid invoice ledger"
                    )
                try:
                    balance = calculate_receivable(
                        original_total_amount=row[4],
                        total_returned_amount=row[6],
                        total_paid_amount=row[7],
                        invoice_status=row[3],
                        due_date=row[5],
                        as_of=today,
                    )
                except ValueError as exc:
                    raise ConflictError(str(exc)) from exc
                current[item.invoice_id] = balance.outstanding_amount
            try:
                validate_snapshot_total(items, record.total_amount)
                position = collection_position(
                    status=record.status,
                    saved_amounts=saved,
                    current_amounts=current,
                    due_date=record.due_date,
                    today=today,
                )
            except ValueError as exc:
                raise ConflictError(str(exc)) from exc
            if status is not None and position.collection_status != status:
                continue
            if overdue_only and not position.is_overdue:
                continue
            if matched < skip:
                matched += 1
                continue
            fields = {
                key: getattr(record, key)
                for key in BillingStatementRead.model_fields
                if key
                not in {"collection_status", "current_outstanding_amount", "is_overdue"}
            }
            output.append(BillingStatementRead(**fields, **asdict(position)))
            if len(output) >= limit:
                break
    finally:
        result.close()
    return output
