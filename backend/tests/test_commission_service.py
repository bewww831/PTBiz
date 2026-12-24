from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest import TestCase
from uuid import uuid4

from sqlalchemy.dialects import postgresql

from app.core.exceptions import ConflictError
from app.services.commission_service import _line, commission_query

D = Decimal
DAY = date(2026, 12, 23)


def sample_row():
    customer = uuid4()
    invoice = SimpleNamespace(
        id=uuid4(),
        customer_id=customer,
        invoice_number="INV-001",
        invoice_date=DAY,
        customer_snapshot={"name": "Customer", "code": "C001"},
        salesman_id=uuid4(),
        salesman_snapshot={"name": "Salesman", "code": "S001", "region": "South"},
        total_amount=D("10700"),
        tax_amount=D("700"),
        commission_rate=D("3"),
        status="issued",
    )
    statement = SimpleNamespace(
        id=uuid4(),
        customer_id=customer,
        billing_statement_number="BS-001",
        billing_date=DAY,
    )
    # Gross credit 2,140 includes VAT 140. Prior payments do not enter the base.
    return statement, invoice, invoice.id, D("2140"), D("140")


class CommissionServiceTests(TestCase):
    def test_line_uses_full_net_sales_not_receivables(self):
        row = _line(sample_row())
        self.assertEqual(row.original_sales_ex_vat, D("10000"))
        self.assertEqual(row.returned_sales_ex_vat, D("2000"))
        self.assertEqual(row.net_sales_ex_vat, D("8000"))
        self.assertEqual(row.commission_amount, D("240"))

    def test_claim_must_match(self):
        statement, invoice, _, returned, tax = sample_row()
        with self.assertRaises(ConflictError):
            _line((statement, invoice, None, returned, tax))

    def test_unrelated_customer_rejected(self):
        statement, invoice, claim, returned, tax = sample_row()
        invoice.customer_id = uuid4()
        with self.assertRaises(ConflictError):
            _line((statement, invoice, claim, returned, tax))

    def test_query_contains_active_documents_and_independent_returns(self):
        stmt = commission_query(DAY, DAY, uuid4())
        sql = str(stmt.compile(dialect=postgresql.dialect())).lower()
        self.assertIn("billing_statements.status", sql)
        self.assertIn("invoices.status", sql)
        self.assertIn("sales_returns.status", sql)
        self.assertIn("billing_statement_reservations", sql)
        self.assertIn("group by sales_returns.invoice_id", sql)
        self.assertIn("sum(sales_returns.tax_amount)", sql)
        self.assertNotIn("payment_allocations", sql)
