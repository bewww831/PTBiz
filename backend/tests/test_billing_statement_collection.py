from datetime import date
from decimal import Decimal
from unittest import TestCase
from uuid import uuid4

from app.services.billing_statement_calculation import collection_position


class BillingCollectionTests(TestCase):
    def setUp(self):
        self.a, self.b = uuid4(), uuid4()
        self.saved = {self.a: Decimal("500.00"), self.b: Decimal("500.00")}

    def position(self, current, status="issued", today=date(2027, 1, 16)):
        return collection_position(
            status=status,
            saved_amounts=self.saved,
            current_amounts=current,
            due_date=date(2027, 1, 15),
            today=today,
        )

    def test_unpaid_and_overdue(self):
        result = self.position(self.saved)
        self.assertEqual(result.collection_status, "issued")
        self.assertEqual(result.current_outstanding_amount, Decimal("1000.00"))
        self.assertTrue(result.is_overdue)

    def test_partial_settlement_and_payment_reversal(self):
        current = {self.a: Decimal("200.00"), self.b: Decimal("500.00")}
        result = self.position(current)
        self.assertEqual(result.collection_status, "partially_paid")
        self.assertEqual(result.current_outstanding_amount, Decimal("700.00"))
        result = self.position(self.saved)
        self.assertEqual(result.collection_status, "issued")

    def test_fully_settled(self):
        result = self.position({self.a: Decimal("0"), self.b: Decimal("0")})
        self.assertEqual(result.collection_status, "paid")
        self.assertFalse(result.is_overdue)

    def test_reversals_may_increase_balance_beyond_snapshot(self):
        current = {self.a: Decimal("600.00"), self.b: Decimal("500.00")}
        result = self.position(current)
        self.assertEqual(result.collection_status, "issued")
        self.assertEqual(result.current_outstanding_amount, Decimal("1100.00"))

    def test_draft_and_cancelled_are_never_overdue(self):
        self.assertFalse(self.position(self.saved, status="draft").is_overdue)
        result = self.position({}, status="cancelled")
        self.assertEqual(result.collection_status, "cancelled")
        self.assertIsNone(result.current_outstanding_amount)
        self.assertFalse(result.is_overdue)

    def test_due_today_is_not_overdue(self):
        self.assertFalse(self.position(self.saved, today=date(2027, 1, 15)).is_overdue)

    def test_missing_invoice_rejected(self):
        with self.assertRaises(ValueError):
            self.position({self.a: Decimal("500.00")})
