from datetime import date
from decimal import Decimal
from unittest import TestCase
from uuid import uuid4

from app.schemas.billing_statement import BillingStatementPreviewRequest
from app.schemas.payment import ReceivableRead
from app.services.billing_statement_calculation import build_billing_preview


def sample():
    customer = uuid4()
    a, b = uuid4(), uuid4()
    request = BillingStatementPreviewRequest(
        customer_id=customer,
        period_start=date(2026, 11, 15),
        period_end=date(2026, 12, 31),
        billing_date=date(2026, 12, 23),
        due_date=date(2027, 1, 15),
        invoice_ids=[b, a],
    )
    positions = {
        id_: ReceivableRead(
            invoice_id=id_,
            invoice_number=number,
            invoice_date=date(2026, 12, 10),
            due_date=date(2027, 1, 1),
            customer_id=customer,
            customer_code="C001",
            customer_name="ร้านตัวอย่าง",
            invoice_status="issued",
            original_total_amount="1000.00",
            total_returned_amount="200.00",
            adjusted_invoice_amount="800.00",
            total_paid_amount="300.00",
            outstanding_amount="500.00",
            payment_status="partially_paid",
            is_overdue=False,
        )
        for id_, number in ((a, "INV-001"), (b, "INV-002"))
    }
    return request, positions


def preview(request, positions, reserved=None, company=None):
    return build_billing_preview(
        request,
        positions=positions,
        reserved_invoice_ids=reserved or set(),
        customer_snapshot={"code": "C001", "name": "ร้านตัวอย่าง"},
        company_snapshot=company or {"name": "บริษัทตัวอย่าง"},
    )


class BillingCalculationTests(TestCase):
    def test_exact_total_after_returns_and_payments(self):
        request, positions = sample()
        result = preview(request, positions)
        self.assertEqual(result.total_amount, Decimal("1000.00"))
        self.assertEqual(result.items[0].invoice_number, "INV-001")
        self.assertEqual(result.items[0].outstanding_amount, Decimal("500.00"))
        self.assertEqual(result.items[1].line_number, 2)

    def test_token_deterministic_regardless_of_selection_order(self):
        request, positions = sample()
        first = preview(request, positions)
        reversed_request = request.model_copy(
            update={"invoice_ids": list(reversed(request.invoice_ids))}
        )
        second = preview(reversed_request, positions)
        self.assertEqual(first.preview_token, second.preview_token)

    def test_payment_or_identity_change_invalidates_preview(self):
        request, positions = sample()
        before = preview(request, positions)
        key = request.invoice_ids[0]
        positions[key] = positions[key].model_copy(
            update={
                "total_paid_amount": Decimal("400.00"),
                "outstanding_amount": Decimal("400.00"),
            }
        )
        after = preview(request, positions)
        self.assertNotEqual(before.preview_token, after.preview_token)
        self.assertEqual(after.total_amount, Decimal("900.00"))
        self.assertNotEqual(
            after.preview_token,
            preview(request, positions, company={"name": "Changed"}).preview_token,
        )

    def test_already_reserved_invoice_rejected(self):
        request, positions = sample()
        with self.assertRaisesRegex(ValueError, "already belongs"):
            preview(request, positions, {request.invoice_ids[0]})

    def test_wrong_customer_and_cancelled_or_paid_invoice(self):
        for fields in (
            {"customer_id": uuid4()},
            {"invoice_status": "cancelled"},
            {"outstanding_amount": Decimal("0.00")},
        ):
            request, positions = sample()
            key = request.invoice_ids[0]
            positions[key] = positions[key].model_copy(update=fields)
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                preview(request, positions)

    def test_outside_period_or_after_billing_date(self):
        for value in (date(2026, 11, 14), date(2026, 12, 24)):
            request, positions = sample()
            key = request.invoice_ids[0]
            positions[key] = positions[key].model_copy(update={"invoice_date": value})
            with (
                self.subTest(value=value),
                self.assertRaisesRegex(ValueError, "outside"),
            ):
                preview(request, positions)

    def test_missing_or_unexpected_positions_rejected(self):
        request, positions = sample()
        positions.pop(request.invoice_ids[0])
        with self.assertRaises(ValueError):
            preview(request, positions)

    def test_total_overflow_rejected(self):
        request, positions = sample()
        maximum = Decimal("999999999999999999.99")
        for key, value in positions.items():
            positions[key] = value.model_copy(
                update={
                    "original_total_amount": maximum,
                    "total_returned_amount": Decimal("0.00"),
                    "adjusted_invoice_amount": maximum,
                    "total_paid_amount": Decimal("0.00"),
                    "outstanding_amount": maximum,
                }
            )
        with self.assertRaisesRegex(ValueError, "money range"):
            preview(request, positions)
