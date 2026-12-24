from datetime import datetime, timedelta
from decimal import Decimal
from unittest import TestCase
from uuid import uuid4

from pydantic import ValidationError

from app.schemas.payment import (
    THAILAND_TIME,
    PaymentAllocationCreate,
    PaymentCancel,
    PaymentCreate,
    PaymentPreviewRequest,
)


def sample(**overrides):
    values = {
        "customer_id": uuid4(),
        "payment_date": datetime.now(THAILAND_TIME).date(),
        "payment_method": "bank_transfer",
        "total_amount": "100.25",
        "allocations": [
            {"invoice_id": uuid4(), "amount": "60.10"},
            {"invoice_id": uuid4(), "amount": "40.15"},
        ],
    }
    values.update(overrides)
    return values


class PaymentSchemaTests(TestCase):
    def test_exact_money_and_multiple_allocations(self):
        request = PaymentPreviewRequest(**sample())
        self.assertEqual(request.total_amount, Decimal("100.25"))
        self.assertEqual(request.allocations[0].amount, Decimal("60.10"))
        self.assertEqual(request.model_dump(mode="json")["total_amount"], "100.25")

    def test_invalid_amounts(self):
        for amount in (
            "0",
            "-1",
            "0.001",
            "NaN",
            "Infinity",
            "1000000000000000000.00",
            True,
            1.1,
            None,
            "not money",
        ):
            with self.subTest(amount=amount), self.assertRaises(ValidationError):
                PaymentAllocationCreate(invoice_id=uuid4(), amount=amount)

    def test_largest_supported_amount_is_exact(self):
        value = "999999999999999999.99"
        request = PaymentPreviewRequest(
            **sample(
                total_amount=value,
                allocations=[{"invoice_id": uuid4(), "amount": value}],
            )
        )
        self.assertEqual(request.total_amount, Decimal(value))

    def test_allocation_total_must_match(self):
        for value in ("100.24", "100.26"):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                PaymentPreviewRequest(**sample(total_amount=value))

    def test_duplicate_invoice_rejected(self):
        invoice_id = uuid4()
        with self.assertRaises(ValidationError):
            PaymentPreviewRequest(
                **sample(
                    allocations=[
                        {"invoice_id": invoice_id, "amount": "60.10"},
                        {"invoice_id": invoice_id, "amount": "40.15"},
                    ]
                )
            )

    def test_empty_and_excessive_allocations_rejected(self):
        for allocations in (
            [],
            [{"invoice_id": uuid4(), "amount": "1"} for _ in range(1001)],
        ):
            with self.assertRaises(ValidationError):
                PaymentPreviewRequest(**sample(allocations=allocations))

    def test_future_payment_date_rejected(self):
        tomorrow = datetime.now(THAILAND_TIME).date() + timedelta(days=1)
        with self.assertRaises(ValidationError):
            PaymentPreviewRequest(**sample(payment_date=tomorrow))

    def test_valid_payment_methods(self):
        for method in ("cash", "bank_transfer", "cheque", "other"):
            with self.subTest(method=method):
                self.assertEqual(
                    PaymentPreviewRequest(
                        **sample(payment_method=method)
                    ).payment_method,
                    method,
                )
        with self.assertRaises(ValidationError):
            PaymentPreviewRequest(**sample(payment_method="unknown"))

    def test_confirmation_requires_request_id_and_preview_token(self):
        with self.assertRaises(ValidationError):
            PaymentCreate(**sample())
        with self.assertRaises(ValidationError):
            PaymentCreate(**sample(), request_id=uuid4(), preview_token="invalid")
        data = PaymentCreate(**sample(), request_id=uuid4(), preview_token="a" * 64)
        self.assertEqual(data.preview_token, "a" * 64)

    def test_unknown_fields_cannot_override_status_or_balance(self):
        with self.assertRaises(ValidationError):
            PaymentPreviewRequest(**sample(status="cancelled"))
        with self.assertRaises(ValidationError):
            PaymentAllocationCreate(
                invoice_id=uuid4(), amount="1", outstanding_before="999"
            )

    def test_optional_text_and_cancellation_reason(self):
        request = PaymentPreviewRequest(**sample(reference="   ", notes=" ABC "))
        self.assertIsNone(request.reference)
        self.assertEqual(request.notes, "ABC")
        self.assertEqual(PaymentCancel(reason=" Correction ").reason, "Correction")
        with self.assertRaises(ValidationError):
            PaymentCancel(reason="   ")
