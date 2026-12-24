from decimal import Decimal
from unittest import TestCase

from app.services.commission_calculation import calculate_commission

D = Decimal


def sample(**changes):
    values = {
        "original_total": D("10700.00"),
        "original_tax": D("700.00"),
        "returned_total": D("2140.00"),
        "returned_tax": D("140.00"),
        "paid_total": D("4280.00"),
        "commission_rate": D("5.00"),
        "invoice_status": "issued",
    }
    values.update(changes)
    return calculate_commission(**values)


class CommissionCalculationTests(TestCase):
    def test_return_discounted_net_and_vat_options(self):
        result = sample()
        self.assertEqual(result.original_ex_vat, D("10000.00"))
        self.assertEqual(result.returned_ex_vat, D("2000.00"))
        self.assertEqual(result.adjusted_ex_vat, D("8000.00"))
        self.assertEqual(result.adjusted_total, D("8560.00"))
        self.assertEqual(result.paid_ex_vat, D("4000.00"))
        self.assertEqual(result.outstanding_total, D("4280.00"))
        self.assertEqual(result.sales_commission_ex_vat, D("400.00"))
        self.assertEqual(result.sales_commission_inc_vat, D("428.00"))
        self.assertEqual(result.collected_commission_ex_vat, D("200.00"))
        self.assertEqual(result.collected_commission_inc_vat, D("214.00"))

    def test_no_payment_versus_full_payment(self):
        unpaid = sample(paid_total=D("0"))
        self.assertEqual(unpaid.sales_commission_ex_vat, D("400.00"))
        self.assertEqual(unpaid.collected_commission_ex_vat, D("0.00"))
        paid = sample(paid_total=D("8560"))
        self.assertEqual(paid.paid_ex_vat, paid.adjusted_ex_vat)
        self.assertEqual(paid.sales_commission_ex_vat, paid.collected_commission_ex_vat)

    def test_cancelled_invoice_has_no_commission(self):
        result = sample(
            invoice_status="cancelled",
            returned_total=D("0"),
            returned_tax=D("0"),
            paid_total=D("0"),
        )
        self.assertEqual(result.original_total, D("10700"))
        self.assertEqual(result.adjusted_total, D("0"))
        self.assertEqual(result.outstanding_total, D("0"))
        self.assertEqual(result.sales_commission_ex_vat, D("0"))
        self.assertEqual(result.collected_commission_inc_vat, D("0"))

    def test_full_return(self):
        result = sample(
            returned_total=D("10700"), returned_tax=D("700"), paid_total=D("0")
        )
        self.assertEqual(result.adjusted_total, D("0"))
        self.assertEqual(result.sales_commission_ex_vat, D("0"))

    def test_no_vat_and_round_half_up(self):
        result = sample(
            original_total=D("0.30"),
            original_tax=D("0"),
            returned_total=D("0"),
            returned_tax=D("0"),
            paid_total=D("0.10"),
            commission_rate=D("5"),
        )
        self.assertEqual(result.sales_commission_ex_vat, D("0.02"))
        self.assertEqual(result.collected_commission_ex_vat, D("0.01"))

    def test_zero_balance_and_zero_rate(self):
        zero = sample(
            original_total=D("0"),
            original_tax=D("0"),
            returned_total=D("0"),
            returned_tax=D("0"),
            paid_total=D("0"),
        )
        self.assertEqual(zero.paid_ex_vat, D("0"))
        self.assertEqual(zero.sales_commission_ex_vat, D("0"))
        result = sample(commission_rate=D("0"))
        self.assertEqual(result.sales_commission_inc_vat, D("0"))

    def test_snapshot_rate(self):
        self.assertEqual(
            sample(commission_rate=D("2.5000")).sales_commission_ex_vat,
            D("200.00"),
        )
        self.assertEqual(sample().sales_commission_ex_vat, D("400.00"))

    def test_reject_invalid_data(self):
        cases = [
            {"original_total": D("-1")},
            {"original_tax": D("20000")},
            {"returned_tax": D("701")},
            {"returned_total": D("11000")},
            {"paid_total": D("8560.01")},
            {"paid_total": D("0.001")},
            {"commission_rate": D("100.0001")},
            {"commission_rate": D("0.00001")},
            {"commission_rate": D("NaN")},
            {"invoice_status": "draft"},
            {"invoice_status": "cancelled"},
        ]
        for changes in cases:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                sample(**changes)

    def test_large_amounts_use_exact_decimal_arithmetic(self):
        amount = D("999999999999999999.99")
        result = sample(
            original_total=amount,
            original_tax=D("0"),
            returned_total=D("0"),
            returned_tax=D("0"),
            paid_total=amount,
            commission_rate=D("100"),
        )
        self.assertEqual(result.sales_commission_inc_vat, amount)
        self.assertEqual(result.collected_commission_inc_vat, amount)
