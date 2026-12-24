from datetime import date
from decimal import Decimal
from io import BytesIO
from os import getenv
from types import SimpleNamespace
from unittest import TestCase
from uuid import uuid4

from pypdf import PdfReader

from app.services.billing_statement_pdf import (
    build_billing_statement_html,
    render_billing_statement_pdf,
)


def sample_statement(count=1):
    return SimpleNamespace(
        id=uuid4(),
        company_snapshot={
            "name_th": "บริษัท ตัวอย่าง พลาสติก จำกัด",
            "address": "99 ถนนตัวอย่าง บางบอน กรุงเทพมหานคร 10150",
            "phone": "02-000-0000",
            "tax_id": "1234567890123",
        },
        customer_snapshot={
            "code": "TEST001",
            "name": "ร้านค้าตัวอย่าง",
            "billing_address": "99 ถนนสุขุมวิท กรุงเทพมหานคร",
            "tax_id": "1234567890120",
        },
        billing_statement_number="BILL-TEST-001",
        billing_date=date(2026, 12, 23),
        period_start=date(2026, 12, 1),
        period_end=date(2026, 12, 23),
        due_date=date(2027, 1, 10),
        notes="<script>alert(1)</script>",
        payment_instructions="ชำระด้วยการโอนเงิน",
        total_amount=Decimal("203.30") * count,
        # Deliberately different from the snapshot.
        current_outstanding_amount=Decimal("0.00"),
        collection_status="paid",
        status="issued",
        cancellation_reason=None,
        items=[
            SimpleNamespace(
                line_number=index,
                invoice_number=f"INV-{index:04}",
                invoice_date=date(2026, 12, 22),
                due_date=date(2027, 1, 5),
                original_total_amount=Decimal("350.00"),
                total_returned_amount=Decimal("46.70"),
                total_paid_amount=Decimal("100.00"),
                outstanding_amount=Decimal("203.30"),
                current_balance=SimpleNamespace(outstanding_amount=Decimal("0.00")),
            )
            for index in range(1, count + 1)
        ],
    )


class BillingStatementPdfTests(TestCase):
    def test_saved_values_and_escaping(self):
        html = build_billing_statement_html(sample_statement())
        for value in (
            "ใบวางบิล",
            "BILL-TEST-001",
            "INV-0001",
            "23/12/2569",
            "01/12/2569",
            "10/01/2570",
            "350.00",
            "46.70",
            "100.00",
            "203.30",
            "สองร้อยสามบาทสามสิบสตางค์",
            "ร้านค้าตัวอย่าง",
            "99 ถนนสุขุมวิท",
            "ผู้วางบิล",
            "ผู้รับวางบิล",
            "ชำระด้วยการโอนเงิน",
            "&lt;script&gt;",
        ):
            self.assertIn(value, html)
        self.assertNotIn("<script>", html)
        self.assertNotIn('class="num">0.00', html)

    def test_cancelled_and_draft_labels(self):
        record = sample_statement()
        record.status = "cancelled"
        record.cancellation_reason = "บันทึกผิด"
        html = build_billing_statement_html(record)
        self.assertIn("เอกสารยกเลิก", html)
        self.assertIn("บันทึกผิด", html)
        self.assertIn("ยอดเดิมที่ยกเลิก", html)
        self.assertIn("BILL-TEST-001 · ยกเลิก", html)
        self.assertNotIn("ผู้รับวางบิล", html)
        record.status = "draft"
        record.billing_statement_number = None
        html = build_billing_statement_html(record)
        self.assertIn("ฉบับร่าง", html)
        self.assertIn("ห้ามใช้เรียกเก็บเงิน", html)
        self.assertNotIn("บันทึกผิด", html)
        self.assertNotIn("ผู้รับวางบิล", html)

    def test_reject_inconsistent_total(self):
        record = sample_statement()
        record.total_amount += Decimal("1.00")
        with self.assertRaisesRegex(ValueError, "reconcile"):
            build_billing_statement_html(record)

    def test_a4_and_paginated_rows(self):
        for count in (1, 60):
            with self.subTest(count=count):
                pdf = render_billing_statement_pdf(
                    sample_statement(count),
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
                self.assertIn("BILL-TEST-001", text)
                for index in range(1, count + 1):
                    self.assertIn(f"INV-{index:04}", text)

    def test_long_notes_paginate(self):
        record = sample_statement()
        record.notes = "รายละเอียดการวางบิล " * 230 + " END-NOTES"
        record.payment_instructions = "รายละเอียดการชำระเงิน " * 200 + " END-PAY"
        pdf = render_billing_statement_pdf(
            record, executable_path=getenv("PTBIZ_TEST_CHROMIUM")
        )
        reader = PdfReader(BytesIO(pdf))
        self.assertGreater(len(reader.pages), 1)
        text = "\n".join(page.extract_text() for page in reader.pages)
        self.assertIn("END-NOTES", text)
        self.assertIn("END-PAY", text)
