from datetime import UTC, date, datetime
from decimal import Decimal
from io import BytesIO
from os import getenv
from unittest import TestCase
from uuid import uuid4

from pypdf import PdfReader

from app.schemas.commission import CommissionLine
from app.services.commission_pdf import build_commission_html, render_commission_pdf
from app.services.commission_report import build_commission_report

D = Decimal
DAY = date(2026, 12, 23)
COMPANY = {"name_th": "บริษัท ตัวอย่าง จำกัด", "address": "กรุงเทพมหานคร"}


def sample_report(count=1, *, selected=False):
    salesman_id = uuid4()
    rows = [
        CommissionLine(
            billing_statement_id=uuid4(),
            billing_statement_number="BS-001",
            billing_date=DAY,
            invoice_id=uuid4(),
            invoice_number=f"INV-{index:04}",
            invoice_date=DAY,
            customer_code="C001",
            customer_name="<script>ตัวอย่าง</script>",
            salesman_id=salesman_id,
            salesman_code="S001",
            salesman_name="สมชาย",
            salesman_region="ภาคกลาง",
            commission_rate=D("3"),
            original_sales_ex_vat=D("1000"),
            returned_sales_ex_vat=D("100"),
            net_sales_ex_vat=D("900"),
            commission_amount=D("27"),
        )
        for index in range(1, count + 1)
    ]
    return build_commission_report(
        rows,
        date_from=date(2026, 12, 1),
        date_to=date(2026, 12, 31),
        salesman_id=salesman_id if selected else None,
        calculated_at=datetime(2026, 12, 23, 13, 0, tzinfo=UTC),
        skip=0,
        limit=500,
    )


class CommissionHtmlTests(TestCase):
    def test_totals_and_escaping(self):
        html = build_commission_html(sample_report(selected=True), COMPANY)
        for value in (
            "รายงานค่าคอมมิชชั่นพนักงานขาย",
            "บริษัท ตัวอย่าง จำกัด",
            "S001 / สมชาย",
            "BS-001",
            "INV-0001",
            "23/12/2569 20:00:00",
            "1,000.00",
            "100.00",
            "900.00",
            "27.00",
            "ยี่สิบเจ็ดบาทถ้วน",
            "ไม่ใช่หลักฐาน",
            "&lt;script&gt;",
        ):
            self.assertIn(value, html)
        self.assertNotIn("<script>", html)

    def test_reject_incomplete(self):
        for changes in (
            {"has_more": True},
            {"skip": 1},
            {"lines": []},
        ):
            report = sample_report().model_copy(update=changes)
            with self.assertRaisesRegex(ValueError, "complete report"):
                build_commission_html(report, COMPANY)

    def test_reject_more_than_500_invoices(self):
        with self.assertRaisesRegex(ValueError, "maximum 500 invoices"):
            build_commission_html(sample_report(501), COMPANY)

    def test_reject_wrong_totals(self):
        report = sample_report()
        report.totals.commission_amount = D("30")
        with self.assertRaisesRegex(ValueError, "do not reconcile"):
            build_commission_html(report, COMPANY)

    def test_empty_period(self):
        html = build_commission_html(sample_report(0), COMPANY)
        self.assertIn("ไม่มีรายการ", html)
        self.assertIn("ศูนย์บาทถ้วน", html)


class CommissionPdfRenderTests(TestCase):
    def test_a4_landscape_and_all_invoices(self):
        for count in (1, 60):
            with self.subTest(count=count):
                pdf = render_commission_pdf(
                    sample_report(count),
                    COMPANY,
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
                    self.assertAlmostEqual(float(page.mediabox.width), 841.89, delta=2)
                    self.assertAlmostEqual(float(page.mediabox.height), 595.28, delta=2)
                    self.assertTrue(page.extract_text().strip())
                for index in range(1, count + 1):
                    self.assertIn(f"INV-{index:04}", text)
