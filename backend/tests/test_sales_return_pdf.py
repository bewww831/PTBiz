from datetime import date
from decimal import Decimal
from io import BytesIO
from os import getenv
from types import SimpleNamespace
from unittest import TestCase
from uuid import uuid4

from pypdf import PdfReader

from app.services.sales_return_pdf import build_return_html, render_return_pdf


def sample_return(count=1):
    invoice_id = uuid4()
    invoice = SimpleNamespace(
        id=invoice_id,
        invoice_date=date(2026, 12, 22),
        company_snapshot={
            "name_th": "บริษัท ตัวอย่าง พลาสติก จำกัด",
            "address": "99 ถนนตัวอย่าง บางบอน กรุงเทพฯ 10150",
            "phone": "02-000-0000",
            "tax_id": "1234567890123",
        },
        customer_snapshot={
            "code": "TEST001",
            "name": "ร้านค้าตัวอย่าง",
            "billing_address": "99 ถนนสุขุมวิท กรุงเทพมหานคร",
        },
        salesman_snapshot={"name": "คุณตัวอย่าง", "region": "ภาคใต้"},
    )
    record = SimpleNamespace(
        invoice_id=invoice_id,
        invoice_number="INV-TEST-001",
        return_number="RET-TEST-001",
        return_date=date(2026, 12, 23),
        customer_name="ร้านค้าตัวอย่าง",
        status="issued",
        cancellation_reason=None,
        reason="สินค้าชำรุด <ตัวอย่าง>",
        notes="<script>alert(1)</script>",
        subtotal=Decimal("200.00") * count,
        discount_amount=Decimal("10.00") * count,
        tax_amount=Decimal("13.30") * count,
        total_amount=Decimal("203.30") * count,
        items=[
            SimpleNamespace(
                line_number=i + 1,
                item_code=f"ITEM-{i + 1:03}",
                item_name="ถาดพลาสติกสีขาว",
                unit_name="โหล",
                quantity=2,
                unit_price=Decimal("100.00"),
                line_subtotal=Decimal("200.00"),
            )
            for i in range(count)
        ],
    )
    return record, invoice


class SalesReturnPdfTests(TestCase):
    def test_saved_values_and_escaped_html(self):
        record, invoice = sample_return()
        html = build_return_html(record, invoice)
        self.assertEqual(html.count('<section class="copy">'), 1)
        for value in (
            "ใบรับคืนสินค้า",
            "INV-TEST-001",
            "RET-TEST-001",
            "23/12/2569",
            "22/12/2569",
            "203.30",
            "สองร้อยสามบาทสามสิบสตางค์",
            "ร้านค้าตัวอย่าง",
            "99 ถนนสุขุมวิท",
            "&lt;script&gt;",
            "&lt;ตัวอย่าง&gt;",
        ):
            self.assertIn(value, html)
        self.assertNotIn("<script>", html)

    def test_cancelled_marker(self):
        record, invoice = sample_return()
        record.status = "cancelled"
        record.cancellation_reason = "บันทึกผิด"
        html = build_return_html(record, invoice)
        self.assertIn("เอกสารยกเลิก", html)
        self.assertIn("บันทึกผิด", html)

    def test_mismatched_invoice_rejected(self):
        record, invoice = sample_return()
        invoice.id = uuid4()
        with self.assertRaises(ValueError):
            build_return_html(record, invoice)

    def test_a4_pdf_and_long_document(self):
        for count in (1, 40):
            with self.subTest(count=count):
                record, invoice = sample_return(count)
                pdf = render_return_pdf(
                    record,
                    invoice,
                    executable_path=getenv("PTBIZ_TEST_CHROMIUM"),
                )
                self.assertTrue(pdf.startswith(b"%PDF"))
                reader = PdfReader(BytesIO(pdf))
                if count == 1:
                    self.assertEqual(len(reader.pages), 1)
                else:
                    self.assertGreater(len(reader.pages), 1)
                text = "\n".join(page.extract_text() for page in reader.pages)
                for page in reader.pages:
                    self.assertAlmostEqual(float(page.mediabox.width), 595.28, delta=2)
                    self.assertAlmostEqual(float(page.mediabox.height), 841.89, delta=2)
                    self.assertTrue(page.extract_text().strip())
                self.assertIn("RET-TEST-001", text)
                self.assertIn("INV-TEST-001", text)
                for n in range(1, count + 1):
                    self.assertIn(f"ITEM-{n:03}", text)
