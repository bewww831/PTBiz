from datetime import UTC, date, datetime
from decimal import Decimal
from unittest import TestCase
from uuid import uuid4

from pydantic import ValidationError

from app.schemas.billing_statement_payment import BillingStatementPaymentRead
from app.schemas.payment import PaymentPreviewRequest
from app.services.billing_statement_payment_rules import (
    validate_reservations,
    validate_statement_payment_scope,
)


class StatementPaymentRulesTests(TestCase):
    def setUp(self):
        self.customer = uuid4()
        self.a, self.b = uuid4(), uuid4()
        self.data = PaymentPreviewRequest(
            customer_id=self.customer,
            payment_date=date(2025, 1, 1),
            payment_method="cash",
            total_amount="25.00",
            allocations=[{"invoice_id": self.a, "amount": "25.00"}],
        )

    def check(self, status="issued", customer=None, ids=None):
        validate_statement_payment_scope(
            status=status,
            customer_id=customer or self.customer,
            invoice_ids=[self.a, self.b] if ids is None else ids,
            data=self.data,
        )

    def test_partial_allocations_are_allowed(self):
        self.check()

    def test_draft_cancelled_and_wrong_customer_are_rejected(self):
        for kwargs in (
            {"status": "draft"},
            {"status": "cancelled"},
            {"customer": uuid4()},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.check(**kwargs)

    def test_invoice_outside_statement_is_rejected(self):
        with self.assertRaises(ValueError):
            self.check(ids=[self.b])

    def test_reservation_membership(self):
        validate_reservations([self.a, self.b], [self.b, self.a])
        for reserved in ([], [self.a], [self.a, self.b, uuid4()]):
            with self.subTest(reserved=reserved), self.assertRaises(ValueError):
                validate_reservations([self.a, self.b], reserved)

    def sample_receipt(self, **overrides):
        values = {
            "payment_id": uuid4(),
            "payment_number": "PAY-TEST-001",
            "payment_date": date(2025, 1, 1),
            "payment_method": "cash",
            "reference": None,
            "status": "issued",
            "issued_at": datetime(2025, 1, 1, tzinfo=UTC),
            "cancelled_at": None,
            "total_payment_amount": "100.00",
            "statement_allocated_amount": "25.00",
            "recorded_before_statement_issue": False,
            "allocations": [
                {
                    "invoice_id": self.a,
                    "invoice_number": "INV-001",
                    "amount": "25.00",
                }
            ],
        }
        return {**values, **overrides}

    def test_receipt_total_separate_from_statement_allocations(self):
        result = BillingStatementPaymentRead(**self.sample_receipt())
        self.assertEqual(result.total_payment_amount, Decimal("100.00"))
        self.assertEqual(result.statement_allocated_amount, Decimal("25.00"))

    def test_nonreconciling_receipt_rejected(self):
        for overrides in (
            {"statement_allocated_amount": "24.99"},
            {"total_payment_amount": "20.00"},
        ):
            with self.subTest(overrides=overrides), self.assertRaises(ValidationError):
                BillingStatementPaymentRead(**self.sample_receipt(**overrides))
