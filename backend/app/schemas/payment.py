"""Payment requests, saved documents and receivable API contracts."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, localcontext
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    BeforeValidator,
    Field,
    field_validator,
    model_validator,
)

from app.schemas.sales import SaleRecord, SaleRequest

THAILAND_TIME = timezone(timedelta(hours=7))
MAX_ALLOCATIONS = 1000
MAX_MONEY = Decimal("999999999999999999.99")
PaymentMethod = Literal["cash", "bank_transfer", "cheque", "other"]
PaymentStatus = Literal["issued", "cancelled"]
ReceivableStatus = Literal[
    "unpaid", "partially_paid", "paid", "fully_credited", "no_balance", "cancelled"
]


def exact_money_input(value: object) -> object:
    """Accept decimal strings, whole integers or Decimal, never binary floats."""
    if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
        raise ValueError("Use a decimal string for money, for example '100.25'")
    return value


PaymentAmount = Annotated[
    Decimal,
    BeforeValidator(exact_money_input),
    Field(gt=0, le=MAX_MONEY, max_digits=20, decimal_places=2, allow_inf_nan=False),
]

BalanceAmount = Annotated[
    Decimal,
    Field(ge=0, le=MAX_MONEY, max_digits=20, decimal_places=2, allow_inf_nan=False),
]


class PaymentAllocationCreate(SaleRequest):
    invoice_id: UUID
    amount: PaymentAmount


class PaymentPreviewRequest(SaleRequest):
    customer_id: UUID
    payment_date: date
    payment_method: PaymentMethod
    reference: str | None = Field(default=None, max_length=255)
    notes: str | None = Field(default=None, max_length=5000)
    total_amount: PaymentAmount
    allocations: list[PaymentAllocationCreate] = Field(
        min_length=1, max_length=MAX_ALLOCATIONS
    )

    @field_validator("reference", "notes")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        return (value.strip() or None) if value is not None else None

    @field_validator("payment_date")
    @classmethod
    def validate_payment_date(cls, value: date) -> date:
        if value > datetime.now(THAILAND_TIME).date():
            raise ValueError("Confirmed payment date cannot be in the future")
        return value

    @model_validator(mode="after")
    def validate_allocations(self):
        ids = [allocation.invoice_id for allocation in self.allocations]
        if len(ids) != len(set(ids)):
            raise ValueError("Each invoice may appear only once per payment")
        with localcontext() as ctx:
            ctx.prec = 50
            allocated = sum((a.amount for a in self.allocations), Decimal("0"))
        if allocated != self.total_amount:
            raise ValueError("Allocated amounts must equal the total payment")
        return self


class PaymentCreate(PaymentPreviewRequest):
    # Retry the same confirmation using the same UUID and preview token.
    request_id: UUID
    preview_token: str = Field(pattern=r"^[a-f0-9]{64}$")


class PaymentCancel(SaleRequest):
    reason: str = Field(min_length=1, max_length=1000)


class ReceivableRead(BaseModel):
    """Server-derived invoice position, never an editable stored balance."""

    invoice_id: UUID
    invoice_number: str
    invoice_date: date
    due_date: date
    customer_id: UUID
    customer_code: str | None
    customer_name: str
    invoice_status: Literal["issued", "cancelled"]
    original_total_amount: BalanceAmount
    total_returned_amount: BalanceAmount
    adjusted_invoice_amount: BalanceAmount
    total_paid_amount: BalanceAmount
    outstanding_amount: BalanceAmount
    payment_status: ReceivableStatus
    is_overdue: bool


class PaymentPreviewAllocation(BaseModel):
    invoice_id: UUID
    invoice_number: str
    invoice_date: date
    due_date: date
    original_total_amount: BalanceAmount
    total_returned_amount: BalanceAmount
    adjusted_invoice_amount: BalanceAmount
    total_paid_amount: BalanceAmount
    outstanding_before: BalanceAmount
    amount: PaymentAmount
    outstanding_after: BalanceAmount


class PaymentPreview(BaseModel):
    customer_id: UUID
    customer_code: str | None
    customer_name: str
    payment_date: date
    payment_method: PaymentMethod
    reference: str | None
    notes: str | None
    total_amount: PaymentAmount
    allocations: list[PaymentPreviewAllocation]
    preview_token: str = Field(pattern=r"^[a-f0-9]{64}$")


class PaymentAllocationRead(SaleRecord):
    payment_id: UUID
    invoice_id: UUID
    invoice_number: str
    invoice_date: date
    amount: PaymentAmount


class PaymentRead(SaleRecord):
    payment_number: str
    request_id: UUID
    customer_id: UUID
    customer_snapshot: dict
    company_snapshot: dict
    payment_date: date
    payment_method: PaymentMethod
    reference: str | None
    notes: str | None
    total_amount: PaymentAmount
    status: PaymentStatus
    issued_at: datetime
    cancelled_at: datetime | None
    cancellation_reason: str | None


class PaymentFullRead(PaymentRead):
    allocations: list[PaymentAllocationRead]
