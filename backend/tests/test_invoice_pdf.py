from datetime import date
from decimal import Decimal
from io import BytesIO
from types import SimpleNamespace
from unittest import TestCase

from app.services.invoice_pdf import (
    build_invoice_html,
    render_invoice_pdf,
    thai_baht,
)


def sample_invoice(count=1):
    items = [
        SimpleNamespace(
            line_number=i + 1,
            item_code=f"ITEM-{i + 1:03}",
            item_name="ถาดพลาสติก <ตัวอย่าง>",
            quantity=12,
            unit_name="ชิ้น",
            unit_price=Decimal("10.0000"),
            line_subtotal=Decimal("120.00"),
        )
        for i in range(count)
    ]
    subtotal = Decimal("120.00") * count
    return SimpleNamespace(
        company_snapshot={"name_th": "บริษัท ตัวอย่าง จำกัด"},
        customer_snapshot={
            "code": "TEST001",
            "name": "ร้านค้าตัวอย่าง",
            "billing_address": "กรุงเทพมหานคร",
        },
        salesman_snapshot=None,
        invoice_number="INV-TEST-001",
        invoice_date=date(2026, 12, 23),
        due_date=date(2027, 1, 22),
        credit_days=30,
        items=items,
        discount_type="none",
        discount_value=Decimal("0"),
        subtotal=subtotal,
        discount_amount=Decimal("0.00"),
        vat_enabled=False,
        vat_rate=Decimal("0"),
        tax_amount=Decimal("0.00"),
        total_amount=subtotal,
        status="issued",
        cancellation_reason=None,
        notes="<script>alert(1)</script>",
    )


class InvoicePdfTests(TestCase):
    def test_baht_words(self):
        cases = {
            "0.00": "ศูนย์บาทถ้วน",
            "1.00": "หนึ่งบาทถ้วน",
            "11.00": "สิบเอ็ดบาทถ้วน",
            "21.25": "ยี่สิบเอ็ดบาทยี่สิบห้าสตางค์",
            "101.00": "หนึ่งร้อยเอ็ดบาทถ้วน",
            "0.50": "ห้าสิบสตางค์",
            "1000001.00": "หนึ่งล้านเอ็ดบาทถ้วน",
            "2400.00": "สองพันสี่ร้อยบาทถ้วน",
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(thai_baht(Decimal(value)), expected)

    def test_three_copies_and_escaped_fields(self):
        html = build_invoice_html(sample_invoice())
        self.assertEqual(html.count('<section class="copy">'), 3)
        self.assertIn("ใบส่งของ(สำรอง)", html)
        self.assertIn("ใบบัญชี", html)
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("&lt;ตัวอย่าง&gt;", html)
        self.assertIn("23/12/2569", html)
        self.assertIn("120.00", html)

    def test_single_copy_and_cancelled_marker(self):
        invoice = sample_invoice()
        invoice.status = "cancelled"
        html = build_invoice_html(invoice, "accounting")
        self.assertEqual(html.count('<section class="copy">'), 1)
        self.assertIn("เอกสารยกเลิก", html)
        self.assertNotIn("ใบส่งของ(สำรอง)", html)

    def test_invalid_copy(self):
        with self.assertRaises(ValueError):
            build_invoice_html(sample_invoice(), "unknown")

    def test_pdf_pages(self):
        from pypdf import PdfReader

        pdf = render_invoice_pdf(sample_invoice())
        self.assertTrue(pdf.startswith(b"%PDF"))
        reader = PdfReader(BytesIO(pdf))
        self.assertEqual(len(reader.pages), 3)
        for page in reader.pages:
            self.assertAlmostEqual(float(page.mediabox.width), 595.28, delta=2)
            self.assertAlmostEqual(float(page.mediabox.height), 841.89, delta=2)
            self.assertIn("INV-TEST-001", page.extract_text())
            self.assertIn("ITEM-001", page.extract_text())

    def test_pdf_long_invoice(self):
        from pypdf import PdfReader

        reader = PdfReader(BytesIO(render_invoice_pdf(sample_invoice(36))))
        count = len(reader.pages)
        self.assertGreater(count, 3)
        self.assertEqual(count % 3, 0)
        pages = [page.extract_text() for page in reader.pages]
        self.assertTrue(all(page.strip() for page in pages))
        per_copy = count // 3
        for index in range(3):
            text = "\n".join(pages[index * per_copy : (index + 1) * per_copy])
            for number in range(1, 37):
                self.assertIn(f"ITEM-{number:03}", text)
