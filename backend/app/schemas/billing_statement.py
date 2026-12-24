"""API contracts for collection documents, not new receivable ledger entries."""

from collections.abc import Sequence
from datetime import date, datetime
from decimal import Decimal, localcontext
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.payment import BalanceAmount, PaymentAmount, ReceivableRead
from app.schemas.sales import SaleRecord, SaleRequest

MAX_STATEMENT_INVOICES = 1000
BillingStatementStatus = Literal["draft", "issued", "cancelled"]
BillingCollectionStatus = Literal[
    "draft", "issued", "partially_paid", "paid", "cancelled"
]
Revision = Annotated[int, Field(strict=True, ge=1, le=2_147_483_647)]
PreviewToken = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
# One saved document uses the existing Numeric(20, 2) amount cap.
StatementAmount = PaymentAmount
# Current balances can exceed the original total after payment reversals.
# 1000 invoices of at most Numeric(20, 2) each fit within 23 digits.
LiveTotal = Annotated[
    Decimal, Field(ge=0, max_digits=23, decimal_places=2, allow_inf_nan=False)
]


class BillingStatementPeriod(SaleRequest):
    """Manual inclusive invoice date range and billing date."""

    customer_id: UUID
    period_start: date
    period_end: date
    billing_date: date

    @model_validator(mode="after")
    def validate_period(self):
        if self.period_start > self.period_end:
            raise ValueError("Billing period start cannot be after its end")
        if self.period_start > self.billing_date:
            raise ValueError("Billing period cannot start after the billing date")
        return self


class BillingStatementPreviewRequest(BillingStatementPeriod):
    due_date: date
    invoice_ids: list[UUID] = Field(min_length=1, max_length=MAX_STATEMENT_INVOICES)
    notes: str | None = Field(default=None, max_length=5000)
    payment_instructions: str | None = Field(default=None, max_length=5000)

    @field_validator("notes", "payment_instructions")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        return (value.strip() or None) if value is not None else None

    @model_validator(mode="after")
    def validate_selection(self):
        if self.due_date < self.billing_date:
            raise ValueError("Payment due date cannot be before billing date")
        if len(self.invoice_ids) != len(set(self.invoice_ids)):
            raise ValueError("Each invoice may appear only once per statement")
        return self


class BillingStatementCreate(BillingStatementPreviewRequest):
    """Save a draft based on a server preview. Retry using the same UUID."""

    request_id: UUID
    preview_token: PreviewToken


class BillingStatementUpdate(BillingStatementPreviewRequest):
    """Full draft replacement with optimistic concurrency protection."""

    expected_revision: Revision
    preview_token: PreviewToken


class BillingStatementIssue(SaleRequest):
    """Confirm a saved draft after showing a fresh server preview."""

    expected_revision: Revision
    preview_token: PreviewToken


class BillingStatementCancel(SaleRequest):
    expected_revision: Revision
    reason: str = Field(min_length=1, max_length=1000)


class BillingStatementItemSnapshot(BaseModel):
    invoice_id: UUID
    line_number: int = Field(ge=1, le=MAX_STATEMENT_INVOICES)
    invoice_number: str
    invoice_date: date
    due_date: date
    original_total_amount: BalanceAmount
    total_returned_amount: BalanceAmount
    total_paid_amount: BalanceAmount
    outstanding_amount: StatementAmount

    @model_validator(mode="after")
    def validate_snapshot_arithmetic(self):
        with localcontext() as ctx:
            ctx.prec = 50
            outstanding = (
                self.original_total_amount
                - self.total_returned_amount
                - self.total_paid_amount
            )
        if outstanding != self.outstanding_amount:
            raise ValueError("Invoice snapshot amounts do not reconcile")
        return self


def validate_snapshot_total(
    items: Sequence[BillingStatementItemSnapshot], total_amount: Decimal
) -> None:
    if len({item.invoice_id for item in items}) != len(items):
        raise ValueError("Duplicate invoice in billing snapshot")
    if sorted(item.line_number for item in items) != list(range(1, len(items) + 1)):
        raise ValueError("Billing line numbers must be consecutive")
    with localcontext() as ctx:
        ctx.prec = 50
        total = sum((item.outstanding_amount for item in items), Decimal("0"))
    if total != total_amount:
        raise ValueError("Billing total does not match invoice snapshots")


class BillingStatementPreview(BillingStatementPreviewRequest):
    """Server-authoritative amounts and identity snapshots for a draft."""

    customer_snapshot: dict
    company_snapshot: dict
    total_amount: StatementAmount
    items: list[BillingStatementItemSnapshot] = Field(
        min_length=1, max_length=MAX_STATEMENT_INVOICES
    )
    preview_token: PreviewToken

    @model_validator(mode="after")
    def validate_totals(self):
        validate_snapshot_total(self.items, self.total_amount)
        if set(self.invoice_ids) != {item.invoice_id for item in self.items}:
            raise ValueError("Preview does not match selected invoices")
        for item in self.items:
            if not (
                self.period_start <= item.invoice_date <= self.period_end
                and item.invoice_date <= self.billing_date
            ):
                raise ValueError("Invoice date is outside the eligible billing period")
        return self


class BillingStatementItemRead(BillingStatementItemSnapshot, SaleRecord):
    billing_statement_id: UUID
    # None on cancelled statements: historical document only.
    current_balance: ReceivableRead | None = None


class BillingStatementRead(SaleRecord):
    billing_statement_number: str | None
    request_id: UUID
    customer_id: UUID
    customer_snapshot: dict
    company_snapshot: dict
    period_start: date
    period_end: date
    billing_date: date
    due_date: date
    notes: str | None
    payment_instructions: str | None
    # Saved draft/issued total (not a second debt).
    total_amount: StatementAmount
    status: BillingStatementStatus
    revision: Revision
    issued_at: datetime | None
    cancelled_at: datetime | None
    cancellation_reason: str | None
    # Live fields supplied by the service from actual invoice receivables.
    collection_status: BillingCollectionStatus
    current_outstanding_amount: LiveTotal | None
    is_overdue: bool


class BillingStatementFullRead(BillingStatementRead):
    items: list[BillingStatementItemRead] = Field(
        min_length=1, max_length=MAX_STATEMENT_INVOICES
    )

    @model_validator(mode="after")
    def validate_saved_total(self):
        validate_snapshot_total(self.items, self.total_amount)
        if any(item.billing_statement_id != self.id for item in self.items):
            raise ValueError("Item does not belong to this billing statement")
        return self
