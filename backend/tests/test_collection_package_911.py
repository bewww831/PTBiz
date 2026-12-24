from datetime import UTC, date, datetime
from decimal import Decimal
from io import BytesIO
from os import getenv
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

import pytest
from pypdf import PdfReader, PdfWriter

from app.schemas.billing_statement import BillingStatementFullRead
from app.services.batch_collection_pdf import (
    merge_collection_pdfs,
    prepare_collection_package,
    render_collection_package,
    scoped_statement,
)

DAY = date(2026, 12, 22)
NOW = datetime(2026, 12, 22, tzinfo=UTC)


def statement(name, count=1):
    sid, cid = uuid4(), uuid4()
    return BillingStatementFullRead(
        id=sid,
        customer_id=cid,
        request_id=uuid4(),
        created_at=NOW,
        updated_at=NOW,
        billing_statement_number=f"BILL-{name}",
        customer_snapshot={"name": name},
        company_snapshot={"name": "Test company"},
        period_start=DAY,
        period_end=DAY,
        billing_date=DAY,
        due_date=DAY,
        notes="private note",
        payment_instructions=None,
        total_amount=100 * count,
        status="issued",
        revision=1,
        issued_at=NOW,
        cancelled_at=None,
        cancellation_reason=None,
        collection_status="issued",
        current_outstanding_amount=100 * count,
        is_overdue=False,
        items=[
            {
                "id": uuid4(),
                "created_at": NOW,
                "updated_at": NOW,
                "billing_statement_id": sid,
                "invoice_id": uuid4(),
                "line_number": i + 1,
                "invoice_number": f"INV-{name}-{i:03}",
                "invoice_date": DAY,
                "due_date": DAY,
                "original_total_amount": 100,
                "total_returned_amount": 0,
                "total_paid_amount": 0,
                "outstanding_amount": 100,
            }
            for i in range(count)
        ],
    )


def line(record, index=0, paid=0):
    item = record.items[index]
    return SimpleNamespace(
        invoice_id=item.invoice_id,
        customer_id=record.customer_id,
        customer_snapshot=record.customer_snapshot,
        invoice_date=DAY,
        invoice_number=item.invoice_number,
        statement_status="issued",
        billing_statement_id=record.id,
        billing_statement_number=record.billing_statement_number,
        original_amount=Decimal(100),
        returned_amount=Decimal(0),
        paid_amount=Decimal(paid),
        outstanding_amount=Decimal(100 - paid),
    )


def batch(lines):
    return SimpleNamespace(
        items=lines,
        invoice_count=len(lines),
        customer_count=len({x.customer_id for x in lines}),
        total_amount=sum(x.outstanding_amount for x in lines),
        batch_number="BATCH-911",
        billing_date=DAY,
        period_start=DAY,
        period_end=DAY,
        salesman_snapshot=None,
    )


def test_scoped_copy_excludes_other_invoices_and_uses_batch_balances():
    saved = statement("ALPHA", 2)
    selected = line(saved, paid=30)
    selected_batch = batch([selected])
    before = saved.model_dump()
    copy, notice = scoped_statement(saved, [selected], selected_batch)
    assert (
        copy.id == saved.id
        and copy.billing_statement_number == saved.billing_statement_number
    )
    assert copy.total_amount == Decimal(70)
    assert len(copy.items) == 1 and copy.items[0].total_paid_amount == Decimal(30)
    assert copy.notes is None and "BATCH-911" in notice
    assert saved.model_dump() == before
    unchanged, notice = scoped_statement(
        saved, [line(saved, 0), line(saved, 1)], selected_batch
    )
    assert unchanged is saved and notice is None


def test_invalid_or_unrelated_data_is_rejected():
    saved = statement("ALPHA")
    other = line(statement("BETA"))
    with pytest.raises(ValueError):
        scoped_statement(saved, [other], batch([other]))
    bad = line(saved)
    bad.customer_id = uuid4()
    with pytest.raises(ValueError):
        scoped_statement(saved, [bad], batch([bad]))
    with pytest.raises(ValueError):
        scoped_statement(saved, [line(saved), line(saved)], batch([line(saved)]))
    with pytest.raises(ValueError):
        scoped_statement(
            saved.model_copy(update={"status": "cancelled"}),
            [line(saved)],
            batch([line(saved)]),
        )


def test_order_and_no_duplicate_documents():
    alpha, beta = statement("ALPHA", 3), statement("BETA")
    rows = [line(beta), line(alpha, 0), line(alpha, 1, paid=10)]
    records = {s.id: s for s in (alpha, beta)}
    with patch(
        "app.services.batch_collection_pdf.get_billing_statement",
        side_effect=lambda db, sid: records[sid],
    ) as load:
        docs = prepare_collection_package(Mock(), batch(rows))
    assert load.call_count == 2
    assert [landscape for _, landscape in docs] == [True, False, False]
    assert "BILL-ALPHA" in docs[1][0] and "BILL-BETA" in docs[2][0]
    assert "INV-ALPHA-002" not in docs[1][0]
    assert "private note" not in docs[1][0]
    with pytest.raises(ValueError):
        prepare_collection_package(Mock(), batch(rows + [rows[0]]))


def test_merge_preserves_all_page_sizes_and_order():
    def pdf(width, height, count):
        writer = PdfWriter()
        for _ in range(count):
            writer.add_blank_page(width, height)
        out = BytesIO()
        writer.write(out)
        return out.getvalue()

    result = PdfReader(
        BytesIO(
            merge_collection_pdfs(
                [
                    pdf(842, 595, 2),
                    pdf(595, 842, 3),
                    pdf(595, 842, 1),
                ]
            )
        )
    )
    assert [(int(p.mediabox.width), int(p.mediabox.height)) for p in result.pages] == (
        [(842, 595)] * 2 + [(595, 842)] * 4
    )


def test_real_multipage_collection_package():
    # Multiple collection pages and a multi-page first customer's statement.
    alpha = statement("ALPHA", 60)
    others = [statement(f"CUSTOMER-{i:02}") for i in range(20)]
    records = {s.id: s for s in [alpha, *others]}
    rows = [line(s, i) for s in records.values() for i in range(len(s.items))]
    with patch(
        "app.services.batch_collection_pdf.get_billing_statement",
        side_effect=lambda db, sid: records[sid],
    ):
        docs = prepare_collection_package(Mock(), batch(rows))
    pdf = render_collection_package(docs, executable_path=getenv("PTBIZ_TEST_CHROMIUM"))
    pages = PdfReader(BytesIO(pdf)).pages
    sizes = [p.mediabox.width > p.mediabox.height for p in pages]
    landscape_count = sum(sizes)
    assert landscape_count >= 2
    assert sizes == [True] * landscape_count + [False] * (len(pages) - landscape_count)
    portrait = "\n".join(p.extract_text() for p in pages[landscape_count:])
    assert portrait.index("BILL-ALPHA") < portrait.index("BILL-CUSTOMER-00")
    assert all(f"INV-ALPHA-{i:03}" in portrait for i in range(60))
    assert len(pages) > landscape_count + len(records)


def test_endpoint_read_only_and_rolls_back_before_render():
    from app.api.v1.endpoints.billing_batches import read_batch_collection_pdf

    db = Mock()
    sid = uuid4()

    def render(_docs):
        db.rollback.assert_called_once()
        return b"%PDF-example"

    with (
        patch("app.api.v1.endpoints.billing_batches.get_batch"),
        patch("app.services.batch_collection_pdf.prepare_collection_package"),
        patch(
            "app.services.batch_collection_pdf.render_collection_package",
            side_effect=render,
        ),
    ):
        result = read_batch_collection_pdf(sid, db)
    assert result.media_type == "application/pdf"
    assert result.headers["Cache-Control"] == "private, no-store"
    assert result.body == b"%PDF-example"
    db.commit.assert_not_called()
    db.add.assert_not_called()
