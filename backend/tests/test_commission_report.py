from datetime import UTC, date, datetime
from decimal import Decimal
from unittest import TestCase
from uuid import uuid4

from app.schemas.commission import CommissionLine
from app.services.commission_report import build_commission_report

D = Decimal
DAY = date(2026, 12, 23)
START = date(2026, 12, 1)
END = date(2026, 12, 31)


def line(salesman_id, *, amount="100.00", rate="3.00", name="Test Salesman"):
    return CommissionLine(
        billing_statement_id=uuid4(),
        billing_statement_number="BS-001",
        billing_date=DAY,
        invoice_id=uuid4(),
        invoice_number="INV-001",
        invoice_date=DAY,
        customer_code="C001",
        customer_name="Test Customer",
        salesman_id=salesman_id,
        salesman_code="S001",
        salesman_name=name,
        salesman_region="Central",
        commission_rate=D(rate),
        original_sales_ex_vat=D(amount),
        returned_sales_ex_vat=D("0"),
        net_sales_ex_vat=D(amount),
        commission_amount=D(amount) * D(rate) / 100,
    )


def report(lines, **changes):
    params = {
        "date_from": START,
        "date_to": END,
        "salesman_id": None,
        "calculated_at": datetime.now(UTC),
        "skip": 0,
        "limit": 100,
    }
    params.update(changes)
    return build_commission_report(iter(lines), **params)


class CommissionReportTests(TestCase):
    def test_summary_includes_all_pages(self):
        first, second = uuid4(), uuid4()
        lines = [
            line(first, amount="1000"),
            line(first, amount="2000", rate="5"),
            line(second, amount="500"),
        ]
        result = report(lines, skip=1, limit=1)
        self.assertEqual(result.totals.invoice_count, 3)
        self.assertEqual(result.totals.net_sales_ex_vat, D("3500"))
        self.assertEqual(result.totals.commission_amount, D("145"))
        self.assertEqual(result.lines, [lines[1]])
        self.assertTrue(result.has_more)
        groups = {r.salesman_id: r for r in result.salesmen}
        self.assertEqual(groups[first].commission_amount, D("130"))
        self.assertEqual(groups[second].commission_amount, D("15"))

    def test_group_uses_id_and_newest_name(self):
        employee = uuid4()
        rows = [line(employee, name="New Name"), line(employee, name="Old Name")]
        result = report(rows)
        self.assertEqual(len(result.salesmen), 1)
        self.assertEqual(result.salesmen[0].salesman_name, "New Name")
        self.assertEqual(result.salesmen[0].invoice_count, 2)

    def test_duplicate_invoice_rejected(self):
        row = line(uuid4())
        with self.assertRaisesRegex(ValueError, "more than once"):
            report([row, row])

    def test_empty_report(self):
        result = report([])
        self.assertEqual(result.totals.invoice_count, 0)
        self.assertEqual(result.totals.commission_amount, D("0"))
        self.assertEqual(result.salesmen, [])
        self.assertFalse(result.has_more)

    def test_invalid_filters(self):
        for changes in (
            {"date_from": END, "date_to": START},
            {"skip": -1},
            {"limit": 0},
            {"limit": 501},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                report([], **changes)

    def test_filtered_rows_must_match(self):
        row = line(uuid4())
        with self.assertRaisesRegex(ValueError, "incorrect salesman"):
            report([row], salesman_id=uuid4())
        with self.assertRaisesRegex(ValueError, "outside billing date"):
            report([row], date_to=date(2026, 12, 22))

    def test_full_report_not_page_count(self):
        result = report([line(uuid4())], skip=20, limit=10)
        self.assertEqual(result.totals.invoice_count, 1)
        self.assertEqual(result.lines, [])
        self.assertFalse(result.has_more)
