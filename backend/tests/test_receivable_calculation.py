from datetime import date, datetime, timedelta
from decimal import Decimal, localcontext
from unittest import TestCase

from app.services.receivable_calculation import (
    MAX_MONEY,
    calculate_allocation_remaining,
    calculate_receivable,
    validate_additional_return,
)

DAY = date(2026, 12, 23)
D = Decimal


def balance(original="10000.00", returned="2000.00", paid="3000.00", **kwargs):
    data = {
        "original_total_amount": D(original),
        "total_returned_amount": D(returned),
        "total_paid_amount": D(paid),
        "invoice_status": "issued",
        "due_date": DAY,
        "as_of": DAY,
    }
    data.update(kwargs)
    return calculate_receivable(**data)


class ReceivableCalculationTests(TestCase):
    def test_partial_payment_and_return(self):
        result = balance()
        self.assertEqual(result.original_total_amount, D("10000.00"))
        self.assertEqual(result.adjusted_invoice_amount, D("8000.00"))
        self.assertEqual(result.total_paid_amount, D("3000.00"))
        self.assertEqual(result.outstanding_amount, D("5000.00"))
        self.assertEqual(result.payment_status, "partially_paid")

    def test_unpaid_and_fully_paid(self):
        self.assertEqual(balance(paid="0").payment_status, "unpaid")
        result = balance(paid="8000")
        self.assertEqual(result.payment_status, "paid")
        self.assertEqual(result.outstanding_amount, D("0.00"))

    def test_fully_credited_is_not_paid(self):
        result = balance(returned="10000", paid="0")
        self.assertEqual(result.payment_status, "fully_credited")
        self.assertEqual(result.outstanding_amount, 0)

    def test_zero_value_invoice(self):
        result = balance(original="0", returned="0", paid="0")
        self.assertEqual(result.payment_status, "no_balance")
        self.assertFalse(result.is_overdue)

    def test_due_date_boundary(self):
        self.assertFalse(balance().is_overdue)
        self.assertFalse(balance(as_of=DAY - timedelta(days=1)).is_overdue)
        self.assertTrue(balance(as_of=DAY + timedelta(days=1)).is_overdue)

    def test_settled_invoice_never_overdue(self):
        for values in (("2000", "8000"), ("10000", "0")):
            with self.subTest(values=values):
                self.assertFalse(
                    balance(
                        returned=values[0],
                        paid=values[1],
                        as_of=DAY + timedelta(days=30),
                    ).is_overdue
                )

    def test_cancelled_invoice_preserves_original_historical_amount(self):
        result = balance(returned="0", paid="0", invoice_status="cancelled")
        self.assertEqual(result.original_total_amount, D("10000"))
        self.assertEqual(result.adjusted_invoice_amount, 0)
        self.assertEqual(result.outstanding_amount, 0)
        self.assertEqual(result.payment_status, "cancelled")
        self.assertFalse(result.is_overdue)

    def test_cancelled_invoice_with_active_adjustments_is_invalid(self):
        for returned, paid in (("1", "0"), ("0", "1")):
            with self.subTest(returned=returned, paid=paid):
                with self.assertRaises(ValueError):
                    balance(returned=returned, paid=paid, invoice_status="cancelled")

    def test_inconsistent_ledger_rejected_not_clamped(self):
        for returned, paid in (("10000.01", "0"), ("2000", "8000.01")):
            with self.subTest(returned=returned, paid=paid):
                with self.assertRaises(ValueError):
                    balance(returned=returned, paid=paid)

    def test_invalid_money(self):
        for value in (
            D("-0.01"),
            D("1.001"),
            D("NaN"),
            D("Infinity"),
            D("1000000000000000000"),
            1.25,
            "1.25",
            True,
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                balance(total_paid_amount=value)

    def test_precision_and_maximum_amount(self):
        with localcontext() as ctx:
            ctx.prec = 6
            result = balance(original=str(MAX_MONEY), returned="0.01", paid="0.01")
        self.assertEqual(result.outstanding_amount, D("999999999999999999.97"))
        self.assertEqual(
            balance(original="0.30", returned="0.10", paid="0.20").outstanding_amount,
            D("0.00"),
        )

    def test_allocation_remaining(self):
        result = balance()
        self.assertEqual(
            calculate_allocation_remaining(result, D("1000.01")), D("3999.99")
        )
        self.assertEqual(calculate_allocation_remaining(result, D("5000")), 0)
        for amount in (D("5000.01"), D("0"), D("-1"), D("0.001")):
            with self.subTest(amount=amount), self.assertRaises(ValueError):
                calculate_allocation_remaining(result, amount)

    def test_cancelled_or_fully_paid_cannot_receive_payment(self):
        for result in (
            balance(paid="8000"),
            balance(returned="0", paid="0", invoice_status="cancelled"),
        ):
            with self.assertRaises(ValueError):
                calculate_allocation_remaining(result, D("1"))

    def test_return_after_payment_requires_sufficient_outstanding(self):
        result = balance()
        validate_additional_return(result, D("5000"))
        validate_additional_return(result, D("0"))
        with self.assertRaisesRegex(ValueError, "refund"):
            validate_additional_return(result, D("5000.01"))
        with self.assertRaises(ValueError):
            validate_additional_return(balance(paid="8000"), D("0.01"))

    def test_cancelled_invoice_cannot_receive_return(self):
        result = balance(returned="0", paid="0", invoice_status="cancelled")
        with self.assertRaises(ValueError):
            validate_additional_return(result, D("0"))

    def test_invalid_dates_or_invoice_status_rejected(self):
        for kwargs in (
            {"due_date": datetime(2026, 12, 23)},
            {"as_of": "2026-12-23"},
            {"invoice_status": "draft"},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                balance(**kwargs)
