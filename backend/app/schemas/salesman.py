from decimal import Decimal
from typing import Annotated

from pydantic import Field, model_validator

from app.schemas.common import Code, RecordSchema, RequestSchema

CommissionRate = Annotated[
    Decimal, Field(ge=0, le=100, max_digits=7, decimal_places=4, allow_inf_nan=False)
]


class SalesmanCreate(RequestSchema):
    code: Code
    name: str = Field(min_length=1, max_length=255)
    nickname: str | None = Field(default=None, max_length=100)
    region: str | None = Field(default=None, max_length=150)
    phone: str | None = Field(default=None, max_length=50)
    email: str | None = Field(default=None, max_length=255)
    notes: str | None = Field(default=None, max_length=5000)
    commission_rate: CommissionRate = Decimal("0")


class SalesmanUpdate(RequestSchema):
    code: Code | None = None
    name: str | None = Field(default=None, min_length=1, max_length=255)
    nickname: str | None = Field(default=None, max_length=100)
    region: str | None = Field(default=None, max_length=150)
    phone: str | None = Field(default=None, max_length=50)
    email: str | None = Field(default=None, max_length=255)
    notes: str | None = Field(default=None, max_length=5000)
    commission_rate: CommissionRate | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def reject_null_required(self):
        for field in ("code", "name", "commission_rate", "is_active"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class SalesmanRead(RecordSchema):
    code: str
    name: str
    nickname: str | None
    region: str | None
    phone: str | None
    email: str | None
    notes: str | None
    commission_rate: Decimal
