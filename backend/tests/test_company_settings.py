from base64 import b64encode
from io import BytesIO

import pytest
from fastapi import HTTPException, Request
from PIL import Image
from pydantic import ValidationError

from app.api.v1.endpoints.company_settings import require_local
from app.core import company_identity
from app.core.invoice_print_settings import (
    InvoicePrintSettings,
    invoice_print_settings,
)
from app.services import company_settings_service as service
from app.services.invoice_pdf import build_invoice_html
from tests.test_invoice_pdf import sample_invoice


@pytest.fixture
def assets(tmp_path, monkeypatch):
    company = tmp_path / "company.json"
    logo = tmp_path / "company-logo.png"
    monkeypatch.setattr(service, "COMPANY_FILE", company)
    monkeypatch.setattr(service, "LOGO_FILE", logo)
    monkeypatch.setattr(company_identity, "COMPANY_FILE", company)
    return company, logo


def encoded_image(format="PNG", dimensions=(20, 20)):
    stream = BytesIO()
    Image.new("RGB", dimensions, "blue").save(stream, format=format)
    return b64encode(stream.getvalue()).decode()


def test_save_and_revision(assets):
    company, _ = assets
    assert service.get_settings()["revision"] == "missing"
    current = service.save_company(
        company_identity.CompanyIdentity(name="Old"), "missing"
    )
    snapshot = company_identity.get_company_snapshot()
    assert snapshot == {"name": "Old"}
    service.save_company(
        company_identity.CompanyIdentity(
            name="New",
            invoice_print=InvoicePrintSettings(delivery="New copy"),
        ),
        current["revision"],
    )
    assert invoice_print_settings(snapshot).delivery == "ใบส่งของ"
    assert company_identity.get_company_snapshot()["invoice_print"]["delivery"] == (
        "New copy"
    )
    before = company.read_bytes()
    with pytest.raises(ValueError, match="Reload"):
        service.save_company(
            company_identity.CompanyIdentity(name="Stale"), current["revision"]
        )
    assert company.read_bytes() == before


@pytest.mark.parametrize("copies", [[], ["delivery", "delivery"], ["other"]])
def test_invalid_copies(copies):
    with pytest.raises(ValidationError):
        InvoicePrintSettings(enabled_copies=copies)


def test_logo(assets):
    company, logo = assets
    service.save_logo(encoded_image("JPEG"))
    assert service.get_settings()["logo_exists"]
    assert service.read_logo().startswith(b"\x89PNG")
    assert not company.exists()
    original = logo.read_bytes()
    for bad in ("not base64", encoded_image("GIF"), encoded_image("PNG", (2001, 1))):
        with pytest.raises(ValueError):
            service.save_logo(bad)
        assert logo.read_bytes() == original
    service.remove_logo()
    assert service.read_logo() is None


def test_invalid_company_does_not_change_logo(assets):
    company, logo = assets
    service.save_logo(encoded_image())
    original = logo.read_bytes()
    company.write_text("invalid json")
    with pytest.raises(ValueError):
        service.remove_logo()
    assert logo.read_bytes() == original


def test_snapshot_copy_set_and_escape():
    invoice = sample_invoice()
    assert build_invoice_html(invoice).count('<section class="copy">') == 3
    invoice.company_snapshot["invoice_print"] = InvoicePrintSettings(
        delivery="<custom>",
        receiver="<receiver>",
        enabled_copies=["delivery"],
    ).model_dump()
    html = build_invoice_html(invoice)
    assert html.count('<section class="copy">') == 1
    assert "&lt;custom&gt;" in html
    assert "&lt;receiver&gt;" in html
    assert "ใบบัญชี" in build_invoice_html(invoice, "accounting")


def request(client="127.0.0.1", host="127.0.0.1", headers=()):
    return Request(
        {
            "type": "http",
            "scheme": "http",
            "path": "/api/v1/company-settings",
            "headers": [(b"host", host.encode()), *headers],
            "client": (client, 1234),
            "server": ("127.0.0.1", 8000),
        }
    )


def test_local_only(monkeypatch):
    monkeypatch.delenv("PTBIZ_ENABLE_LOCAL_SETTINGS", raising=False)
    with pytest.raises(HTTPException, match="disabled"):
        require_local(request())
    monkeypatch.setenv("PTBIZ_ENABLE_LOCAL_SETTINGS", "1")
    require_local(request(headers=[(b"origin", b"http://localhost:5173")]))
    for req in (
        request(client="192.168.1.2"),
        request(host="example.com"),
        request(headers=[(b"origin", b"https://example.com")]),
        request(headers=[(b"x-forwarded-for", b"127.0.0.1")]),
    ):
        with pytest.raises(HTTPException) as error:
            require_local(req)
        assert error.value.status_code == 403
