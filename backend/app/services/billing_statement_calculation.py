"""Pure eligibility, exact totals and deterministic billing previews."""

from collections.abc import Mapping, Set
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from hashlib import sha256
from json import dumps
from uuid import UUID

from app.schemas.billing_statement import (
    BillingCollectionStatus,
    BillingStatementItemSnapshot,
    BillingStatementPreview,
    BillingStatementPreviewRequest,
    BillingStatementStatus,
)
from app.schemas.payment import MAX_MONEY, ReceivableRead


def build_billing_preview(
    data: BillingStatementPreviewRequest,
    *,
    positions: Mapping[UUID, ReceivableRead],
    reserved_invoice_ids: Set[UUID],
    customer_snapshot: dict,
    company_snapshot: dict,
) -> BillingStatementPreview:
    """Build a statement from current receivables; never change the ledger.

    Invoice dates filter eligible documents, not historical payment activity.
    The caller is responsible for obtaining a consistent, locked DB snapshot.
    """
    selected = set(data.invoice_ids)
    if selected != set(positions):
        raise ValueError("Selected invoice records are missing or unexpected")
    if selected & reserved_invoice_ids:
        raise ValueError("An invoice already belongs to an issued billing statement")

    ordered = sorted(
        positions.values(),
        key=lambda row: (row.invoice_date, row.invoice_number, str(row.invoice_id)),
    )
    items = []
    for index, row in enumerate(ordered, start=1):
        if positions.get(row.invoice_id) is not row:
            raise ValueError("Invoice position does not match its ID")
        if row.customer_id != data.customer_id:
            raise ValueError("All invoices must belong to the selected customer")
        if row.invoice_status != "issued" or row.outstanding_amount <= 0:
            raise ValueError(f"Invoice {row.invoice_number} is not outstanding")
        if not (
            data.period_start <= row.invoice_date <= data.period_end
            and row.invoice_date <= data.billing_date
        ):
            raise ValueError(
                f"Invoice {row.invoice_number} is outside the billing period"
            )

        items.append(
            BillingStatementItemSnapshot(
                invoice_id=row.invoice_id,
                line_number=index,
                invoice_number=row.invoice_number,
                invoice_date=row.invoice_date,
                due_date=row.due_date,
                original_total_amount=row.original_total_amount,
                total_returned_amount=row.total_returned_amount,
                total_paid_amount=row.total_paid_amount,
                outstanding_amount=row.outstanding_amount,
            )
        )

    with localcontext() as ctx:
        ctx.prec = 50
        total = sum((item.outstanding_amount for item in items), Decimal("0.00"))
    if total <= 0 or total > MAX_MONEY:
        raise ValueError("Billing total is outside the supported money range")

    # Strip request-ID/revision/token fields from create/update subclasses.
    fields = data.model_dump(include=set(BillingStatementPreviewRequest.model_fields))
    fields["invoice_ids"] = [item.invoice_id for item in items]
    preview = BillingStatementPreview(
        **fields,
        customer_snapshot=customer_snapshot,
        company_snapshot=company_snapshot,
        total_amount=total,
        items=items,
        preview_token="0" * 64,
    )
    return preview.model_copy(update={"preview_token": preview_fingerprint(preview)})


def preview_fingerprint(preview: BillingStatementPreview) -> str:
    """Reproduce a preview fingerprint from validated saved snapshots."""
    serialized = dumps(
        preview.model_dump(mode="json", exclude={"preview_token"}),
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    # A change detector, not an authorization credential. Services always
    # recalculate from locked invoice rows before trusting a confirmation.
    return sha256(serialized.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class CollectionPosition:
    collection_status: BillingCollectionStatus
    current_outstanding_amount: Decimal | None
    is_overdue: bool


def collection_position(
    *,
    status: BillingStatementStatus,
    saved_amounts: Mapping[UUID, Decimal],
    current_amounts: Mapping[UUID, Decimal],
    due_date: date,
    today: date,
) -> CollectionPosition:
    """Derive collection progress without mutating the saved document."""
    if status == "cancelled":
        return CollectionPosition("cancelled", None, False)
    if not saved_amounts or set(saved_amounts) != set(current_amounts):
        raise ValueError("Billing snapshot and current invoices do not match")
    if any(value < 0 for value in current_amounts.values()):
        raise ValueError("Negative outstanding balance")
    with localcontext() as ctx:
        ctx.prec = 50
        outstanding = sum(current_amounts.values(), Decimal("0.00"))
    if status == "draft":
        collection: BillingCollectionStatus = "draft"
    elif status == "issued":
        if outstanding == 0:
            collection = "paid"
        elif any(current_amounts[key] < value for key, value in saved_amounts.items()):
            collection = "partially_paid"
        else:
            collection = "issued"
    else:
        raise ValueError("Invalid billing statement status")
    return CollectionPosition(
        collection,
        outstanding,
        status == "issued" and outstanding > 0 and today > due_date,
    )
