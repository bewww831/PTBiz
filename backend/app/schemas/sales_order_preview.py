from datetime import date
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel

from app.schemas.sales import ItemType, TotalsRead


class SalesOrderPreviewItem(BaseModel):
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
    allocated_discount: Decimal
    allocated_tax: Decimal
    line_total: Decimal


class SalesOrderPreview(TotalsRead):
    customer_id: UUID
    salesman_id: UUID | None
    order_date: date
    due_date: date
    credit_days: int
    notes: str | None
    items: list[SalesOrderPreviewItem]
