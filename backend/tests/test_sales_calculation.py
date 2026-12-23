from decimal import Decimal
from random import Random
from unittest import TestCase

from app.services.sales_calculation import PricedLine, calculate_sale


def line(quantity: int, price: str) -> PricedLine:
    return PricedLine(quantity, Decimal(price))


class TestSalesCalculation(TestCase):
    def test_independent_packaging_prices(self):
        result = calculate_sale([line(12, "10"), line(1, "100")])
        self.assertEqual(result.subtotal, Decimal("220.00"))
        self.assertEqual(result.lines[0].line_total, Decimal("120.00"))
        self.assertEqual(result.lines[1].line_total, Decimal("100.00"))

    def test_amount_discount_and_vat(self):
        result = calculate_sale(
            [line(10, "1000"), line(5, "1000")],
            discount_type="amount",
            discount_value=Decimal("500"),
            vat_enabled=True,
            vat_rate=Decimal("7"),
        )
        self.assertEqual(result.subtotal, Decimal("15000.00"))
        self.assertEqual(result.discount_amount, Decimal("500.00"))
        self.assertEqual(result.tax_amount, Decimal("1015.00"))
        self.assertEqual(result.total_amount, Decimal("15515.00"))

    def test_percentage_discount_then_vat(self):
        result = calculate_sale(
            [line(1, "15000")],
            discount_type="percentage",
            discount_value=Decimal("5"),
            vat_enabled=True,
            vat_rate=Decimal("7"),
        )
        self.assertEqual(result.discount_amount, Decimal("750.00"))
        self.assertEqual(result.tax_amount, Decimal("997.50"))
        self.assertEqual(result.total_amount, Decimal("15247.50"))

    def test_half_up_rounding_per_line(self):
        result = calculate_sale([line(1, "0.005"), line(1, "0.005")])
        self.assertEqual(result.subtotal, Decimal("0.02"))

    def test_rounding_allocation_tie_is_stable(self):
        result = calculate_sale(
            [line(1, "0.01")] * 3,
            discount_type="amount",
            discount_value=Decimal("0.01"),
        )
        self.assertEqual(
            [item.allocated_discount for item in result.lines],
            [Decimal("0.01"), Decimal("0.00"), Decimal("0.00")],
        )

    def test_full_discount_and_zero_price(self):
        result = calculate_sale(
            [line(1, "10"), line(3, "0")],
            discount_type="percentage",
            discount_value=Decimal("100"),
            vat_enabled=True,
            vat_rate=Decimal("7"),
        )
        self.assertEqual(result.total_amount, 0)
        self.assertEqual(result.tax_amount, 0)

    def test_invalid_inputs_rejected(self):
        for lines, options in [
            ([], {}),
            ([line(0, "10")], {}),
            ([line(1, "-1")], {}),
            ([line(1, "NaN")], {}),
            ([line(1, "0.00001")], {}),
            ([line(1, "1")], {"vat_rate": Decimal("7")}),
            ([line(1, "1")], {"vat_enabled": True, "vat_rate": Decimal("101")}),
            ([line(1, "1")], {"discount_value": Decimal("1")}),
            (
                [line(1, "1")],
                {"discount_type": "amount", "discount_value": Decimal("2")},
            ),
            (
                [line(1, "1")],
                {"discount_type": "percentage", "discount_value": Decimal("101")},
            ),
            (
                [line(1, "1")],
                {"discount_type": "amount", "discount_value": Decimal("0.001")},
            ),
            ([line(2_147_483_647, "99999999999999.9999")], {}),
        ]:
            with self.subTest(lines=lines, options=options):
                with self.assertRaises(ValueError):
                    calculate_sale(lines, **options)

    def test_allocations_always_reconcile(self):
        rng = Random(42)
        for _ in range(200):
            lines = [
                PricedLine(rng.randint(1, 100), Decimal(rng.randrange(10000)) / 100)
                for _ in range(rng.randint(1, 20))
            ]
            result = calculate_sale(
                lines,
                discount_type="percentage",
                discount_value=Decimal(rng.randrange(10001)) / 100,
                vat_enabled=True,
                vat_rate=Decimal(rng.randrange(10001)) / 100,
            )
            self.assertEqual(
                sum(x.allocated_discount for x in result.lines),
                result.discount_amount,
            )
            self.assertEqual(
                sum(x.allocated_tax for x in result.lines), result.tax_amount
            )
            self.assertEqual(
                sum(x.line_total for x in result.lines), result.total_amount
            )
            self.assertTrue(
                all(0 <= x.allocated_discount <= x.line_subtotal for x in result.lines)
            )
