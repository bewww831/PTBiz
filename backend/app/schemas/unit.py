from typing import Annotated

from pydantic import Field, StringConstraints, model_validator

from app.schemas.common import RecordSchema, RequestSchema

UnitCode = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_upper=True,
        min_length=1,
        max_length=30,
    ),
]


class UnitBase(RequestSchema):
    code: UnitCode
    name_th: str = Field(min_length=1, max_length=100)
    name_en: str = Field(min_length=1, max_length=100)


class UnitCreate(UnitBase):
    pass


class UnitUpdate(RequestSchema):
    code: UnitCode | None = None
    name_th: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
    )
    name_en: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
    )
    is_active: bool | None = None

    @model_validator(mode="after")
    def validate_update(self):
        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class UnitRead(RecordSchema):
    code: str
    name_th: str
    name_en: str
