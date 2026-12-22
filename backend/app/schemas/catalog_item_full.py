from uuid import UUID

from pydantic import Field, model_validator

from app.schemas.catalog_item import (
    CatalogItemCreate,
    CatalogItemRead,
)
from app.schemas.catalog_item_unit import (
    CatalogItemUnitRead,
    PositiveQuantity,
    SellingPrice,
)
from app.schemas.common import Code, RequestSchema


class PackagingCreate(RequestSchema):
    unit_id: UUID
    packaging_code: Code
    parent_packaging_code: Code | None = None
    quantity_per_parent: PositiveQuantity = 1
    selling_price: SellingPrice | None = None
    is_sellable: bool = True


class CatalogItemFullCreate(CatalogItemCreate):
    units: list[PackagingCreate] = Field(
        min_length=1,
        max_length=50,
    )

    @model_validator(mode="after")
    def validate_units(self):
        codes = [unit.packaging_code for unit in self.units]

        if len(codes) != len(set(codes)):
            raise ValueError("Packaging codes must be unique.")

        roots = [unit for unit in self.units if unit.parent_packaging_code is None]

        if len(roots) != 1:
            raise ValueError("Exactly one base unit is required.")

        if roots[0].quantity_per_parent != 1:
            raise ValueError("The base unit quantity must be 1.")

        if self.item_type == "service" and len(self.units) != 1:
            raise ValueError("Services support only one base unit.")

        for unit in self.units:
            parent = unit.parent_packaging_code

            if parent is not None and parent not in codes:
                raise ValueError(f"Unknown parent packaging code: {parent}")

            if parent == unit.packaging_code:
                raise ValueError("A packaging unit cannot reference itself.")

            if (
                self.item_type == "product"
                and unit.is_sellable
                and unit.selling_price is None
            ):
                raise ValueError(f"Selling price required for {unit.packaging_code}.")

        if not any(unit.is_sellable for unit in self.units):
            raise ValueError("At least one sellable unit is required.")

        return self


class CatalogItemFullRead(CatalogItemRead):
    units: list[CatalogItemUnitRead]
