from pydantic import Field, model_validator

from app.schemas.common import RecordSchema, RequestSchema


class CategoryBase(RequestSchema):
    name: str = Field(min_length=1, max_length=150)
    description: str | None = Field(
        default=None,
        max_length=2000,
    )


class CategoryCreate(CategoryBase):
    pass


class CategoryUpdate(RequestSchema):
    name: str | None = Field(
        default=None,
        min_length=1,
        max_length=150,
    )
    description: str | None = Field(
        default=None,
        max_length=2000,
    )
    is_active: bool | None = None

    @model_validator(mode="after")
    def validate_update(self):
        for field in ("name", "is_active"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class CategoryRead(RecordSchema):
    name: str
    description: str | None
