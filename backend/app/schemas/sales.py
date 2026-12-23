"""Request and response contracts for order and invoice APIs."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

Quantity = Annotated[int, Field(strict=True, ge=1, le=2_147_483_647)]
CreditDays = Annotated[int, Field(strict=True, ge=0, le=2_147_483_647)]
UnitPrice = Annotated[
    Decimal, Field(ge=0, max_digits=18, decimal_places=4, allow_inf_nan=False)
]
DiscountValue = Annotated[
    Decimal, Field(ge=0, max_digits=20, decimal_places=4, allow_inf_nan=False)
]
Rate = Annotated[
    Decimal, Field(ge=0, le=100, max_digits=7, decimal_places=4, allow_inf_nan=False)
]
DiscountType = Literal["none", "amount", "percentage"]
ItemType = Literal["product", "service"]


class SaleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SalesOrderItemCreate(SaleRequest):
    catalog_item_id: UUID | None = None
    catalog_item_unit_id: UUID | None = None
    item_name: str | None = Field(default=None, min_length=1, max_length=255)
    unit_name: str | None = Field(default=None, min_length=1, max_length=100)
    quantity: Quantity
    unit_price: UnitPrice | None = None

    @model_validator(mode="after")
    def validate_source(self):
        has_item = self.catalog_item_id is not None
        has_unit = self.catalog_item_unit_id is not None
        if has_item != has_unit:
            raise ValueError("Select both the catalogue item and its selling unit")
        if has_item:
            if self.item_name is not None or self.unit_name is not None:
                raise ValueError("Catalogue names must be resolved by the backend")
        elif (
            self.item_name is None or self.unit_name is None or self.unit_price is None
        ):
            raise ValueError("Manual services require a name, unit and price")
        return self


class SalesOrderCreate(SaleRequest):
    customer_id: UUID
    salesman_id: UUID | None = None
    order_date: date
    due_date: date | None = None
    credit_days: CreditDays | None = None
    discount_type: DiscountType = "none"
    discount_value: DiscountValue = Decimal("0")
    vat_enabled: bool = Field(default=False, strict=True)
    vat_rate: Rate = Decimal("0")
    notes: str | None = Field(default=None, max_length=5000)
    items: list[SalesOrderItemCreate] = Field(min_length=1, max_length=1000)

    @model_validator(mode="after")
    def validate_terms(self):
        if self.due_date is not None and self.due_date < self.order_date:
            raise ValueError("Due date cannot be before the order date")
        if self.discount_type == "none" and self.discount_value != 0:
            raise ValueError("No discount requires a zero discount value")
        if self.discount_type == "percentage" and self.discount_value > 100:
            raise ValueError("Discount percentage cannot exceed 100")
        if (
            self.discount_type == "amount"
            and self.discount_value != self.discount_value.quantize(Decimal("0.01"))
        ):
            raise ValueError("Fixed discount must use at most two decimal places")
        if not self.vat_enabled and self.vat_rate != 0:
            raise ValueError("Disabled VAT requires a zero VAT rate")
        return self


class SalesOrderUpdate(SalesOrderCreate):
    """Full draft replacement; server assigns IDs and recalculates totals."""


class InvoiceIssue(SaleRequest):
    invoice_date: date | None = None
    due_date: date | None = None

    @model_validator(mode="after")
    def validate_dates(self):
        if (
            self.invoice_date is not None
            and self.due_date is not None
            and self.due_date < self.invoice_date
        ):
            raise ValueError("Due date cannot be before the invoice date")
        return self


class InvoiceCancel(SaleRequest):
    reason: str = Field(min_length=1, max_length=1000)


class SaleRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    created_at: datetime
    updated_at: datetime


class TotalsRead(BaseModel):
    subtotal: Decimal
    discount_type: DiscountType
    discount_value: Decimal
    discount_amount: Decimal
    vat_enabled: bool
    vat_rate: Decimal
    tax_amount: Decimal
    total_amount: Decimal


class SaleLineRead(SaleRecord):
    line_number: int
    catalog_item_id: UUID | None
    catalog_item_unit_id: UUID | None
    item_type: ItemType
    item_code: str | None
    item_name: str
    unit_name: str
    packaging_code: str | None
    base_quantity: int
    quantity: int
    unit_price: Decimal
    line_subtotal: Decimal


class SalesOrderItemRead(SaleLineRead):
    sales_order_id: UUID


class SalesOrderRead(SaleRecord, TotalsRead):
    order_number: str
    customer_id: UUID
    salesman_id: UUID | None
    order_date: date
    due_date: date | None
    credit_days: int
    status: Literal["draft", "issued"]
    notes: str | None


class SalesOrderFullRead(SalesOrderRead):
    items: list[SalesOrderItemRead]


class InvoiceItemRead(SaleLineRead):
    invoice_id: UUID
    sales_order_item_id: UUID
    allocated_discount: Decimal
    allocated_tax: Decimal
    line_total: Decimal


class InvoiceRead(SaleRecord, TotalsRead):
    invoice_number: str
    sales_order_id: UUID
    customer_id: UUID
    salesman_id: UUID | None
    customer_snapshot: dict
    salesman_snapshot: dict | None
    company_snapshot: dict
    commission_rate: Decimal
    invoice_date: date
    due_date: date
    credit_days: int
    status: Literal["issued", "cancelled"]
    notes: str | None
    issued_at: datetime
    cancelled_at: datetime | None
    cancellation_reason: str | None


class InvoiceFullRead(InvoiceRead):
    items: list[InvoiceItemRead]
