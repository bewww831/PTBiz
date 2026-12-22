from typing import Annotated

from pydantic import Field, model_validator

from app.schemas.common import Code, RecordSchema, RequestSchema

CreditDays = Annotated[int, Field(strict=True, ge=0, le=2147483647)]


class CustomerCreate(RequestSchema):
    code: Code
    name: str = Field(min_length=1, max_length=255)
    contact_name: str | None = Field(default=None, max_length=150)
    phone: str | None = Field(default=None, max_length=50)
    email: str | None = Field(default=None, max_length=255)
    tax_id: str | None = Field(default=None, max_length=20)
    branch_code: str | None = Field(default=None, max_length=50)
    billing_address: str | None = Field(default=None, max_length=5000)
    shipping_address: str | None = Field(default=None, max_length=5000)
    province: str | None = Field(default=None, max_length=100)
    postal_code: str | None = Field(default=None, max_length=10)
    notes: str | None = Field(default=None, max_length=5000)
    credit_days: CreditDays = 0


class CustomerUpdate(RequestSchema):
    code: Code | None = None
    name: str | None = Field(default=None, min_length=1, max_length=255)
    contact_name: str | None = Field(default=None, max_length=150)
    phone: str | None = Field(default=None, max_length=50)
    email: str | None = Field(default=None, max_length=255)
    tax_id: str | None = Field(default=None, max_length=20)
    branch_code: str | None = Field(default=None, max_length=50)
    billing_address: str | None = Field(default=None, max_length=5000)
    shipping_address: str | None = Field(default=None, max_length=5000)
    province: str | None = Field(default=None, max_length=100)
    postal_code: str | None = Field(default=None, max_length=10)
    notes: str | None = Field(default=None, max_length=5000)
    credit_days: CreditDays | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def reject_null_required(self):
        for field in ("code", "name", "credit_days", "is_active"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class CustomerRead(RecordSchema):
    code: str
    name: str
    contact_name: str | None
    phone: str | None
    email: str | None
    tax_id: str | None
    branch_code: str | None
    billing_address: str | None
    shipping_address: str | None
    province: str | None
    postal_code: str | None
    notes: str | None
    credit_days: int
