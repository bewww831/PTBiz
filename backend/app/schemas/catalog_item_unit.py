from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import Field, model_validator

from app.schemas.common import Code, RecordSchema, RequestSchema

PositiveQuantity = Annotated[
    int,
    Field(
        strict=True,
        ge=1,
        le=2_147_483_647,
    ),
]

SellingPrice = Annotated[
    Decimal,
    Field(
        ge=0,
        max_digits=18,
        decimal_places=4,
        allow_inf_nan=False,
    ),
]


class CatalogItemUnitBase(RequestSchema):
    unit_id: UUID
    packaging_code: Code
    parent_item_unit_id: UUID | None = None
    quantity_per_parent: PositiveQuantity = 1
    selling_price: SellingPrice | None = None
    is_sellable: bool = True


class CatalogItemUnitCreate(CatalogItemUnitBase):
    @model_validator(mode="after")
    def validate_root_unit(self):
        if self.parent_item_unit_id is None and self.quantity_per_parent != 1:
            raise ValueError("A base unit must have a quantity of 1")
        return self


class CatalogItemUnitUpdate(RequestSchema):
    unit_id: UUID | None = None
    packaging_code: Code | None = None
    parent_item_unit_id: UUID | None = None
    quantity_per_parent: PositiveQuantity | None = None
    selling_price: SellingPrice | None = None
    is_sellable: bool | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def validate_update(self):
        required_fields = (
            "unit_id",
            "packaging_code",
            "quantity_per_parent",
            "is_sellable",
            "is_active",
        )

        for field in required_fields:
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")

        return self


class CatalogItemUnitRead(RecordSchema):
    catalog_item_id: UUID
    unit_id: UUID
    packaging_code: str
    parent_item_unit_id: UUID | None
    quantity_per_parent: int
    base_quantity: int
    selling_price: Decimal | None
    is_sellable: bool
