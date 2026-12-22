from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator

from app.schemas.common import Code, RecordSchema, RequestSchema

ItemType = Literal["product", "service"]


class CatalogItemBase(RequestSchema):
    code: Code
    name: str = Field(min_length=1, max_length=255)
    item_type: ItemType
    category_id: UUID | None = None
    description: str | None = Field(
        default=None,
        max_length=5000,
    )


class CatalogItemCreate(CatalogItemBase):
    pass


class CatalogItemUpdate(RequestSchema):
    code: Code | None = None
    name: str | None = Field(
        default=None,
        min_length=1,
        max_length=255,
    )
    category_id: UUID | None = None
    description: str | None = Field(
        default=None,
        max_length=5000,
    )
    is_active: bool | None = None

    @model_validator(mode="after")
    def validate_update(self):
        for field in ("code", "name", "is_active"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class CatalogItemRead(RecordSchema):
    code: str
    name: str
    item_type: ItemType
    category_id: UUID | None
    description: str | None
