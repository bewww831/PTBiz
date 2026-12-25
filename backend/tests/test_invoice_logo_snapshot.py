"""Logo history tests use temporary files and never touch the company assets."""

from base64 import b64decode
from io import BytesIO

import pytest
from PIL import Image

from app.core import company_identity
from app.core.invoice_logo_snapshot import (
    KEY,
    MAX_SNAPSHOT_BYTES,
    PRINT_SIDE,
    capture_invoice_logo,
    saved_logo_html,
)
from app.services import invoice_pdf
from tests.test_invoice_pdf import sample_invoice


@pytest.fixture
def logo_path(tmp_path, monkeypatch):
    monkeypatch.setattr(company_identity, "COMPANY_FILE", tmp_path / "company.json")
    return tmp_path / "company-logo.png"


def write_logo(path, color, size=(100, 60)):
    Image.new("RGBA", size, color).save(path, format="PNG")


def render(snapshot, monkeypatch):
    invoice = sample_invoice()
    invoice.company_snapshot = snapshot
    monkeypatch.setattr(invoice_pdf, "_fonts", lambda: "")
    return invoice_pdf.build_invoice_html(invoice)


def test_new_invoice_keeps_logo_after_replacement_and_removal(logo_path, monkeypatch):
    write_logo(logo_path, "blue")
    original_company = {"name": "Example", "invoice_print": {"delivery": "Delivery"}}
    original = capture_invoice_logo(original_company)
    assert KEY not in original_company
    first = saved_logo_html(original)
    assert first and "data:image/png;base64," in first
    write_logo(logo_path, "red")
    second = capture_invoice_logo(original_company)
    assert saved_logo_html(second) != first
    logo_path.unlink()

    def unexpected():
        pytest.fail("Historical invoice must not read current logo")

    monkeypatch.setattr(invoice_pdf, "_logo", unexpected)
    assert render(original, monkeypatch).count(first) == 3
    assert render(second, monkeypatch).count(saved_logo_html(second)) == 3


def test_no_logo_is_frozen(logo_path, monkeypatch):
    snapshot = capture_invoice_logo({"name": "No logo company"})
    assert KEY in snapshot and snapshot[KEY] is None
    write_logo(logo_path, "green")
    monkeypatch.setattr(invoice_pdf, "_logo", lambda: "<img id='current'>")
    html = render(snapshot, monkeypatch)
    assert "id='current'" not in html
    assert '<img class="logo"' not in html


def test_legacy_invoice_uses_current_logo(monkeypatch):
    assert saved_logo_html({"name": "Legacy"}) is None
    monkeypatch.setattr(invoice_pdf, "_logo", lambda: "<img id='legacy-current'>")
    assert render({"name": "Legacy"}, monkeypatch).count("id='legacy-current'") == 3


def test_large_logo_is_bounded_and_transparent(logo_path):
    write_logo(logo_path, (10, 20, 30, 0), size=(1800, 900))
    saved = capture_invoice_logo({"name": "Print test"})
    raw = b64decode(saved[KEY])
    assert len(raw) <= MAX_SNAPSHOT_BYTES
    with Image.open(BytesIO(raw)) as result:
        assert result.size == (PRINT_SIDE, PRINT_SIDE // 2)
        assert result.convert("RGBA").getpixel((0, 0))[3] == 0


def test_corrupt_current_logo_fails(logo_path):
    logo_path.write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="logo"):
        capture_invoice_logo({"name": "Example"})


@pytest.mark.parametrize("value", ["<script>", "bm90IGFuIGltYWdl", 42, "", False])
def test_corrupt_snapshot_never_uses_live_logo(value, monkeypatch):
    monkeypatch.setattr(invoice_pdf, "_logo", lambda: pytest.fail("Live fallback"))
    with pytest.raises(ValueError, match="historical invoice logo"):
        render({"name": "Example", KEY: value}, monkeypatch)


def test_dense_logo_bounded(logo_path):
    # Deterministic noisy RGBA logo triggers the compact-palette path.
    from random import Random

    rng = Random(112)
    image = Image.frombytes("RGBA", (320, 320), rng.randbytes(320 * 320 * 4))
    image.save(logo_path, format="PNG")
    snapshot = capture_invoice_logo({"name": "Dense"})
    raw = b64decode(snapshot[KEY])
    assert len(raw) <= MAX_SNAPSHOT_BYTES
    assert saved_logo_html(snapshot)
    with Image.open(BytesIO(raw)) as saved:
        assert saved.size == (320, 320)
        assert saved.convert("RGBA").getchannel("A").getextrema()[0] < 255
