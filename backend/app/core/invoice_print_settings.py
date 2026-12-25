"""Per-document printing preferences copied into new invoice company snapshots."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

CopyKey = Literal["delivery", "reserve", "accounting"]
CopyLabel = Annotated[str, Field(min_length=1, max_length=80)]
COPY_ORDER = ("delivery", "reserve", "accounting")


class InvoicePrintSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    delivery: CopyLabel = "ใบส่งของ"
    reserve: CopyLabel = "ใบส่งของ(สำรอง)"
    accounting: CopyLabel = "ใบบัญชี"
    enabled_copies: list[CopyKey] = Field(
        default_factory=lambda: ["delivery", "reserve", "accounting"],
        min_length=1,
        max_length=3,
    )
    receiver: CopyLabel = "ผู้รับสินค้า"
    delivery_person: CopyLabel = "ผู้ส่งสินค้า"
    authorized: CopyLabel = "ผู้มีอำนาจลงนาม"

    @field_validator("enabled_copies")
    @classmethod
    def unique_copies(cls, value):
        if len(set(value)) != len(value):
            raise ValueError("Duplicate invoice copy")
        return [key for key in COPY_ORDER if key in value]


def invoice_print_settings(snapshot: dict) -> InvoicePrintSettings:
    raw = snapshot.get("invoice_print")
    return (
        InvoicePrintSettings.model_validate(raw)
        if raw is not None
        else InvoicePrintSettings()
    )
