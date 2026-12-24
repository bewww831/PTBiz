"""Read-only receipt allocations associated with billing statement invoices."""

from datetime import date, datetime
from decimal import localcontext
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.schemas.payment import PaymentAmount, PaymentMethod, PaymentStatus


class BillingStatementPaymentAllocation(BaseModel):
    invoice_id: UUID
    invoice_number: str
    amount: PaymentAmount


class BillingStatementPaymentRead(BaseModel):
    payment_id: UUID
    payment_number: str
    payment_date: date
    payment_method: PaymentMethod
    reference: str | None
    status: PaymentStatus
    issued_at: datetime
    cancelled_at: datetime | None
    # Total receipt can include invoices outside this statement.
    total_payment_amount: PaymentAmount
    statement_allocated_amount: PaymentAmount
    recorded_before_statement_issue: bool | None
    allocations: list[BillingStatementPaymentAllocation] = Field(
        min_length=1, max_length=1000
    )

    @model_validator(mode="after")
    def validate_allocated_amount(self):
        if len({row.invoice_id for row in self.allocations}) != len(self.allocations):
            raise ValueError("Duplicate invoice in receipt allocations")
        with localcontext() as ctx:
            ctx.prec = 50
            allocated = sum(row.amount for row in self.allocations)
        if (
            allocated != self.statement_allocated_amount
            or allocated > self.total_payment_amount
        ):
            raise ValueError("Receipt allocations for statement do not reconcile")
        return self
