from datetime import date
from decimal import Decimal
from io import BytesIO
from os import getenv
from types import SimpleNamespace
from unittest import TestCase

from pypdf import PdfReader

from app.services.payment_pdf import build_payment_html, render_payment_pdf


def sample_payment(count=1):
    return SimpleNamespace(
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
        payment_number="PAY-TEST-001",
        payment_date=date(2026, 12, 23),
        payment_method="bank_transfer",
        reference="ABC<123>",
        notes="<script>alert(1)</script>",
        total_amount=Decimal("203.30") * count,
        status="issued",
        cancellation_reason=None,
        allocations=[
            SimpleNamespace(
                invoice_number=f"INV-TEST-{index:03}",
                invoice_date=date(2026, 12, 22),
                amount=Decimal("203.30"),
            )
            for index in range(1, count + 1)
        ],
    )


class PaymentPdfTests(TestCase):
    def test_saved_fields_and_escaping(self):
        html = build_payment_html(sample_payment())
        for value in (
            "ใบรับชำระเงิน",
            "PAY-TEST-001",
            "INV-TEST-001",
            "23/12/2569",
            "22/12/2569",
            "203.30",
            "สองร้อยสามบาทสามสิบสตางค์",
            "เงินโอน",
            "ร้านค้าตัวอย่าง",
            "99 ถนนสุขุมวิท",
            "ABC&lt;123&gt;",
            "&lt;script&gt;",
        ):
            self.assertIn(value, html)
        self.assertNotIn("<script>", html)

    def test_cancelled_receipt_is_marked(self):
        record = sample_payment()
        record.status = "cancelled"
        record.cancellation_reason = "บันทึกผิด"
        html = build_payment_html(record)
        self.assertIn("เอกสารยกเลิก", html)
        self.assertIn("บันทึกผิด", html)
        self.assertIn("ยอดเดิมที่ยกเลิก", html)
        self.assertIn("PAY-TEST-001 · ยกเลิก", html)

    def test_a4_and_paginated_allocations(self):
        for count in (1, 60):
            with self.subTest(count=count):
                pdf = render_payment_pdf(
                    sample_payment(count),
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
                self.assertIn("PAY-TEST-001", text)
                for index in range(1, count + 1):
                    self.assertIn(f"INV-TEST-{index:03}", text)
