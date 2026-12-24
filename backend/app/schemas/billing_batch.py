from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.schemas.sales import SaleRequest


class BatchFilters(SaleRequest):
    scope: Literal["salesman", "all_salesmen", "direct", "company"]
    salesman_id: UUID | None = None
    period_start: date
    period_end: date
    billing_date: date
    include_older: bool = False
    selected_invoice_ids: list[UUID] | None = None

    @model_validator(mode="after")
    def validate_filters(self):
        if (self.scope == "salesman") != (self.salesman_id is not None):
            raise ValueError("Provide salesman_id only for the salesman scope")
        if self.period_start > min(self.period_end, self.billing_date):
            raise ValueError("Invalid invoice period or billing date")
        ids = self.selected_invoice_ids
        if ids is not None and len(ids) != len(set(ids)):
            raise ValueError("Duplicate invoice selection")
        return self


class BatchLine(BaseModel):
    invoice_id: UUID
    invoice_number: str
    invoice_date: date
    due_date: date
    original_amount: Decimal
    returned_amount: Decimal
    paid_amount: Decimal
    outstanding_amount: Decimal
    kind: Literal["new", "carry_forward"]
    billing_statement_id: UUID | None
    billing_statement_number: str | None


class BatchTotals(BaseModel):
    invoice_count: int = 0
    new_count: int = 0
    carry_forward_count: int = 0
    new_amount: Decimal = Decimal("0.00")
    carry_forward_amount: Decimal = Decimal("0.00")
    total_amount: Decimal = Decimal("0.00")


class BatchCustomer(BatchTotals):
    customer_id: UUID
    customer_name: str
    customer_code: str | None
    invoices: list[BatchLine] = Field(default_factory=list)


class BatchGroup(BatchTotals):
    salesman_id: UUID | None
    salesman_name: str | None
    salesman_code: str | None
    region: str | None
    customer_count: int = 0
    customers: list[BatchCustomer] = Field(default_factory=list)


class BatchPreview(BatchTotals):
    filters: BatchFilters
    calculated_at: datetime
    customer_count: int = 0
    groups: list[BatchGroup] = Field(default_factory=list)
    preview_token: str = ""


class BatchConfirm(SaleRequest):
    filters: BatchFilters
    preview_token: str = Field(pattern=r"^[a-f0-9]{64}$")
    request_id: UUID
    due_date: date | None = None

    @model_validator(mode="after")
    def validate_due_date(self):
        if self.due_date is not None and self.due_date < self.filters.billing_date:
            raise ValueError("Due date cannot precede billing date")
        return self


class BatchSummary(BaseModel):
    id: UUID
    run_id: UUID
    batch_number: str
    salesman_id: UUID | None
    salesman_snapshot: dict | None
    billing_date: date
    period_start: date
    period_end: date
    confirmed_at: datetime
    total_amount: Decimal
    customer_count: int
    invoice_count: int


class BatchItemRead(BaseModel):
    invoice_id: UUID
    invoice_number: str
    invoice_date: date
    customer_id: UUID
    customer_snapshot: dict
    billing_statement_id: UUID
    billing_statement_number: str | None
    statement_status: str
    kind: Literal["new", "carry_forward"]
    original_amount: Decimal
    returned_amount: Decimal
    paid_amount: Decimal
    outstanding_amount: Decimal


class BatchDetail(BatchSummary):
    items: list[BatchItemRead]


class RunRead(BaseModel):
    id: UUID
    request_id: UUID
    scope: Literal["salesman", "all_salesmen", "direct", "company"]
    period_start: date
    period_end: date
    billing_date: date
    confirmed_at: datetime
    total_amount: Decimal
    batches: list[BatchSummary]
