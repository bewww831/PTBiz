"""API contracts for item-level return documents."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.schemas.sales import ItemType, Quantity, SaleRecord, SaleRequest

ReturnStatus = Literal["issued", "cancelled"]


class ReturnItemRequest(SaleRequest):
    invoice_item_id: UUID
    quantity: Quantity


class ReturnPreviewRequest(SaleRequest):
    invoice_id: UUID
    return_date: date
    reason: str = Field(min_length=1, max_length=1000)
    notes: str | None = Field(default=None, max_length=5000)
    items: list[ReturnItemRequest] = Field(min_length=1, max_length=1000)

    @model_validator(mode="after")
    def validate_unique_items(self):
        ids = [item.invoice_item_id for item in self.items]
        if len(ids) != len(set(ids)):
            raise ValueError("An invoice item may appear only once per return")
        return self


class SalesReturnCreate(ReturnPreviewRequest):
    # Must be reused for retries of the same confirmation operation.
    request_id: UUID
    # A preview hash is an optional concurrency precondition. The UI sends it.
    preview_token: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")


class SalesReturnCancel(SaleRequest):
    reason: str = Field(min_length=1, max_length=1000)


class ReturnTotals(BaseModel):
    subtotal: Decimal
    discount_amount: Decimal
    tax_amount: Decimal
    total_amount: Decimal


class ReturnItemSource(BaseModel):
    """Display fields read from the original immutable invoice line."""

    invoice_item_id: UUID
    original_line_number: int
    item_type: ItemType
    item_code: str | None
    item_name: str
    unit_name: str
    packaging_code: str | None
    base_quantity: int
    original_quantity: int
    unit_price: Decimal


class ReturnAvailabilityItem(ReturnItemSource):
    returned_quantity: int
    remaining_quantity: int
    original_line_subtotal: Decimal
    original_allocated_discount: Decimal
    original_allocated_tax: Decimal
    original_line_total: Decimal


class ReturnAvailability(BaseModel):
    invoice_id: UUID
    invoice_number: str
    invoice_date: date
    customer_id: UUID
    customer_name: str
    invoice_status: Literal["issued", "cancelled"]
    original_total_amount: Decimal
    total_returned_amount: Decimal
    adjusted_invoice_amount: Decimal
    items: list[ReturnAvailabilityItem]


class ReturnValuedItem(ReturnItemSource):
    line_number: int
    quantity: int
    line_subtotal: Decimal
    allocated_discount: Decimal
    allocated_tax: Decimal
    line_total: Decimal


class ReturnPreviewItem(ReturnValuedItem):
    returned_quantity_before: int
    remaining_quantity_after: int


class ReturnPreview(ReturnTotals):
    invoice_id: UUID
    invoice_number: str
    customer_id: UUID
    customer_name: str
    return_date: date
    reason: str
    notes: str | None
    adjusted_invoice_amount_after: Decimal
    preview_token: str
    items: list[ReturnPreviewItem]


class SalesReturnItemRead(SaleRecord, ReturnValuedItem):
    sales_return_id: UUID


class SalesReturnRead(SaleRecord, ReturnTotals):
    return_number: str
    request_id: UUID
    invoice_id: UUID
    invoice_number: str
    customer_id: UUID
    customer_code: str | None
    customer_name: str
    return_date: date
    reason: str
    notes: str | None
    status: ReturnStatus
    issued_at: datetime
    cancelled_at: datetime | None
    cancellation_reason: str | None


class SalesReturnFullRead(SalesReturnRead):
    items: list[SalesReturnItemRead]
