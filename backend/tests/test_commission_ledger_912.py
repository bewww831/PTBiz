from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql

from app.core.exceptions import ConflictError
from app.schemas.commission import BaselineReview
from app.services.commission_ledger_service import (
    ledger_line,
    ledger_query,
    review_baseline,
)
from app.services.commission_pdf import build_commission_html
from app.services.commission_report import build_commission_report

DAY = date(2026, 12, 1)
D = Decimal


def invoice(name="Rep"):
    return SimpleNamespace(
        id=uuid4(),
        customer_id=uuid4(),
        salesman_id=uuid4(),
        salesman_snapshot={"name": name},
        customer_snapshot={"name": "Customer", "code": "C1"},
        invoice_number="INV-1",
        invoice_date=DAY,
    )


def event(inv, typ, net, commission, batch=None):
    return ledger_line(
        {
            "net_delta": D(net),
            "commission_delta": D(commission),
            "rate": D("3"),
            "event_type": typ,
            "event_key": f"{typ}:{uuid4()}",
        },
        inv,
        DAY,
        batch,
    )


def report(lines, salesman_id=None):
    return build_commission_report(
        lines,
        date_from=DAY,
        date_to=DAY,
        salesman_id=salesman_id,
        calculated_at=datetime.now(UTC),
        skip=0,
        limit=500,
    ).model_copy(update={"basis": "permanent_invoice_ledger_ex_vat"})


def test_sale_return_reversal_and_duplicate():
    inv = invoice()
    rows = [
        event(inv, "sale", "10000", "300"),
        event(inv, "return", "-1000", "-30"),
        event(inv, "return_cancel", "1000", "30"),
    ]
    result = report(rows)
    assert result.totals.commission_amount == D("300")
    assert result.totals.net_sales_ex_vat == D("10000")
    assert result.totals.returned_sales_ex_vat == D("0")
    with pytest.raises(ValueError):
        report([rows[0], rows[0]])


def test_batch_reference_not_payment_eligibility():
    sql = str(ledger_query(DAY, DAY).compile(dialect=postgresql.dialect())).lower()
    assert "payment" not in sql
    assert "billing_batch_items" in sql and "limit" in sql
    assert "commission_entries" in sql and "commission_baselines" in sql
    assert "invoices.status" not in sql.split("where")[-1]
    assert "greatest" in sql


def test_review_cannot_overwrite():
    db = Mock()
    db.execute.return_value.rowcount = 0
    with pytest.raises(ConflictError):
        review_baseline(
            db, uuid4(), BaselineReview(decision="include", confirmation="REVIEWED")
        )
    db.commit.assert_not_called()
    db.rollback.assert_called_once()
    db.reset_mock()
    db.execute.return_value.rowcount = 1
    review_baseline(
        db,
        uuid4(),
        BaselineReview(decision="already_accounted", confirmation="REVIEWED"),
    )
    db.commit.assert_called_once()


def test_pdf_summary_then_detail_and_negative_amount():
    a, b = invoice("Alpha"), invoice("Beta")
    lines = [event(a, "sale", "100", "3"), event(b, "return", "-100", "-3", "BATCH-X")]
    result = report(lines)
    html = build_commission_html(result, {"name": "PTBiz"})
    assert html.count('<section class="ledger-section">') == 3
    assert html.index("สรุปผู้บริหาร") < html.index("Alpha") < html.rindex("Beta")
    assert "BATCH-X" in html and "-3.00" in html
    individual = build_commission_html(
        report([lines[0]], a.salesman_id), {"name": "PTBiz"}
    )
    assert individual.count('<section class="ledger-section">') == 1
    assert "Beta" not in individual


def test_real_pdf_sections():
    from io import BytesIO
    from os import getenv

    from pypdf import PdfReader

    from app.services.commission_pdf import render_commission_pdf

    if getenv("PTBIZ_COMMISSION_PDF_TEST") != "1":
        pytest.skip("Set PTBIZ_COMMISSION_PDF_TEST=1 with Chromium installed")
    a, b = invoice("Alpha"), invoice("Beta")
    data = report([event(a, "sale", "100", "3"), event(b, "sale", "200", "6")])
    pdf = render_commission_pdf(
        data, {"name": "PTBiz"}, executable_path=getenv("PTBIZ_TEST_CHROMIUM")
    )
    pages = PdfReader(BytesIO(pdf)).pages
    assert len(pages) >= 3
    assert all(p.mediabox.width > p.mediabox.height for p in pages)
    assert "Alpha" in pages[1].extract_text()
    assert "Beta" in pages[-1].extract_text()
