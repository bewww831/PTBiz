"""Live salesman commission report contracts (not payment records)."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

ZERO = Decimal("0.00")


class CommissionLine(BaseModel):
    event_key: str | None = None
    event_type: str = "sale"
    batch_number: str | None = None
    billing_statement_id: UUID | None
    billing_statement_number: str | None
    billing_date: date
    invoice_id: UUID
    invoice_number: str
    invoice_date: date
    customer_id: UUID | None = None
    customer_code: str | None
    customer_name: str
    salesman_id: UUID
    salesman_code: str | None
    salesman_name: str
    salesman_region: str | None
    commission_rate: Decimal
    original_sales_ex_vat: Decimal
    returned_sales_ex_vat: Decimal
    net_sales_ex_vat: Decimal
    commission_amount: Decimal


class CommissionTotals(BaseModel):
    invoice_count: int = 0
    original_sales_ex_vat: Decimal = ZERO
    returned_sales_ex_vat: Decimal = ZERO
    net_sales_ex_vat: Decimal = ZERO
    commission_amount: Decimal = ZERO


class SalesmanCommissionSummary(CommissionTotals):
    salesman_id: UUID
    salesman_code: str | None
    salesman_name: str
    salesman_region: str | None


class CommissionReport(BaseModel):
    date_from: date
    date_to: date
    salesman_id: UUID | None = None
    calculated_at: datetime
    pending_legacy_count: int = 0
    basis: Literal[
        "issued_billing_statement_net_sales_ex_vat", "permanent_invoice_ledger_ex_vat"
    ] = "issued_billing_statement_net_sales_ex_vat"
    totals: CommissionTotals
    salesmen: list[SalesmanCommissionSummary]
    lines: list[CommissionLine]
    skip: int = Field(ge=0)
    limit: int = Field(ge=1, le=500)
    has_more: bool


class BaselineReview(BaseModel):
    decision: Literal["include", "already_accounted"]
    confirmation: Literal["REVIEWED"]


class LegacyBaseline(BaseModel):
    invoice_id: UUID
    invoice_number: str
    invoice_date: date
    customer_name: str
    salesman_name: str
    opening_net: Decimal
    opening_commission: Decimal
    pending_adjustment: Decimal
