"""Load the private company settings used for immutable invoice snapshots."""

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.core.invoice_print_settings import InvoicePrintSettings

COMPANY_FILE = Path(__file__).resolve().parents[1] / "assets" / "company.json"


class CompanyIdentity(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=255)
    name_th: str | None = Field(default=None, max_length=255)
    address: str | None = Field(default=None, max_length=5000)
    tax_id: str | None = Field(default=None, max_length=20)
    phone: str | None = Field(default=None, max_length=50)
    fax: str | None = Field(default=None, max_length=50)
    invoice_print: InvoicePrintSettings | None = None


def get_company_snapshot() -> dict:
    try:
        identity = CompanyIdentity.model_validate_json(
            COMPANY_FILE.read_text(encoding="utf-8-sig")
        )
    except (OSError, ValidationError) as exc:
        raise ValueError(
            "Configure app/assets/company.json before issuing invoices."
        ) from exc
    return identity.model_dump(mode="json", exclude_none=True)
