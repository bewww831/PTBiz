from dataclasses import replace
from decimal import Decimal
from random import Random
from unittest import TestCase
from uuid import uuid4

from app.services.return_calculation import (
    ReturnLineInput,
    calculate_return,
    calculate_return_line,
)

D = Decimal


def example(**changes):
    line = ReturnLineInput(
        invoice_item_id=uuid4(),
        original_quantity=10,
        original_subtotal=D("5000.00"),
        original_discount=D("500.00"),
        original_tax=D("315.00"),
        quantity=2,
    )
    return replace(line, **changes)


def add_credit(original, credit):
    return replace(
        original,
        returned_quantity=original.returned_quantity + credit.quantity,
        returned_subtotal=original.returned_subtotal + credit.line_subtotal,
        returned_discount=original.returned_discount + credit.allocated_discount,
        returned_tax=original.returned_tax + credit.allocated_tax,
    )


class TestReturnCalculation(TestCase):
    def test_partial_return_with_discount_and_vat(self):
        r = calculate_return([example()])
        self.assertEqual(r.subtotal, D("1000.00"))
        self.assertEqual(r.discount_amount, D("100.00"))
        self.assertEqual(r.tax_amount, D("63.00"))
        self.assertEqual(r.total_amount, D("963.00"))

    def test_full_return_reconciles(self):
        r = calculate_return_line(example(quantity=10))
        self.assertEqual(r.line_total, D("4815.00"))
        self.assertEqual(r.remaining_quantity_after, 0)

    def test_multiple_lines(self):
        a = example()
        b = example(
            original_quantity=2,
            quantity=1,
            original_subtotal=D("200.00"),
            original_discount=D("0"),
            original_tax=D("0"),
        )
        result = calculate_return([a, b])
        self.assertEqual(result.total_amount, D("1063.00"))
        self.assertEqual(len(result.lines), 2)

    def test_previous_return_reduces_remaining_quantity(self):
        original = example()
        state = add_credit(original, calculate_return_line(original))
        result = calculate_return_line(replace(state, quantity=8))
        self.assertEqual(result.returned_quantity_before, 2)
        self.assertEqual(result.remaining_quantity_after, 0)
        self.assertEqual(result.line_total, D("3852.00"))

    def test_tiny_split_returns_reconcile(self):
        original = example(
            original_quantity=3,
            quantity=1,
            original_subtotal=D("0.02"),
            original_discount=D("0.01"),
            original_tax=D("0.01"),
        )
        state = original
        for _ in range(3):
            line = calculate_return_line(state)
            self.assertGreaterEqual(line.line_total, D("0"))
            self.assertGreaterEqual(line.line_subtotal, line.allocated_discount)
            state = add_credit(state, line)
        self.assertEqual(state.returned_subtotal, original.original_subtotal)
        self.assertEqual(state.returned_discount, original.original_discount)
        self.assertEqual(state.returned_tax, original.original_tax)

    def test_cancelled_return_removed_from_aggregate(self):
        original = example(
            original_quantity=3,
            quantity=1,
            original_subtotal=D("0.05"),
            original_discount=D("0.02"),
            original_tax=D("0.01"),
        )
        first = calculate_return_line(original)
        second = calculate_return_line(add_credit(original, first))
        # Cancel the first return. The second retains its immutable amounts.
        active_state = add_credit(original, second)
        final = calculate_return_line(replace(active_state, quantity=2))
        state = add_credit(active_state, final)
        self.assertEqual(state.returned_subtotal, original.original_subtotal)
        self.assertEqual(state.returned_discount, original.original_discount)
        self.assertEqual(state.returned_tax, original.original_tax)

    def test_zero_price_and_full_discount(self):
        free = example(
            original_subtotal=D("0"),
            original_discount=D("0"),
            original_tax=D("0"),
        )
        fully_discounted = example(original_discount=D("5000"), original_tax=D("0"))
        self.assertEqual(calculate_return([free]).total_amount, D("0.00"))
        self.assertEqual(calculate_return([fully_discounted]).total_amount, D("0.00"))

    def test_over_return_rejected(self):
        cases = (
            example(quantity=11),
            example(quantity=2, returned_quantity=9),
            example(quantity=1, returned_quantity=10),
        )
        for line in cases:
            with self.subTest(line=line):
                with self.assertRaises(ValueError):
                    calculate_return_line(line)

    def test_invalid_quantities(self):
        for quantity in (0, -1, True, 1.5, 2_147_483_648):
            with self.subTest(quantity=quantity):
                with self.assertRaises(ValueError):
                    calculate_return_line(example(quantity=quantity))
        with self.assertRaises(ValueError):
            calculate_return_line(example(returned_quantity=-1))

    def test_invalid_money_and_discount(self):
        cases = (
            example(original_subtotal=D("-1")),
            example(original_subtotal=D("NaN")),
            example(original_tax=D("0.001")),
            example(original_discount=D("5000.01")),
            example(original_subtotal=D("1000000000000000000")),
            example(original_tax=1),
        )
        for line in cases:
            with self.subTest(line=line):
                with self.assertRaises(ValueError):
                    calculate_return_line(line)

    def test_invalid_return_history(self):
        cases = (
            example(returned_subtotal=D("1")),
            example(returned_quantity=1, returned_discount=D("1")),
            example(returned_quantity=1, returned_tax=D("315.01")),
            example(returned_quantity=1, returned_subtotal=D("4500.01")),
            example(
                returned_quantity=1,
                returned_subtotal=D("5001"),
                returned_discount=D("501"),
            ),
        )
        for line in cases:
            with self.subTest(line=line):
                with self.assertRaises(ValueError):
                    calculate_return_line(line)

    def test_empty_and_duplicate_lines(self):
        with self.assertRaises(ValueError):
            calculate_return([])
        line = example()
        with self.assertRaises(ValueError):
            calculate_return([line, line])

    def test_document_total_overflow(self):
        lines = [
            example(
                original_quantity=1,
                quantity=1,
                original_subtotal=D("999999999999999999.99"),
                original_discount=D("0"),
                original_tax=D("0"),
            )
            for _ in range(2)
        ]
        with self.assertRaises(ValueError):
            calculate_return(lines)

    def test_random_partitions_preserve_every_satang(self):
        rng = Random(20261223)
        for _ in range(300):
            quantity = rng.randint(1, 100)
            gross = rng.randint(0, 10000)
            discount = rng.randint(0, gross)
            tax = rng.randint(0, 1000)
            state = example(
                original_quantity=quantity,
                original_subtotal=D(gross) / 100,
                original_discount=D(discount) / 100,
                original_tax=D(tax) / 100,
            )
            while state.returned_quantity < quantity:
                remaining = quantity - state.returned_quantity
                part = rng.randint(1, remaining)
                credit = calculate_return_line(replace(state, quantity=part))
                self.assertEqual(
                    credit.line_total,
                    credit.line_subtotal
                    - credit.allocated_discount
                    + credit.allocated_tax,
                )
                state = add_credit(state, credit)
                self.assertLessEqual(state.returned_discount, state.original_discount)
                self.assertLessEqual(state.returned_tax, state.original_tax)
                self.assertLessEqual(state.returned_subtotal, state.original_subtotal)
            self.assertEqual(state.returned_subtotal, state.original_subtotal)
            self.assertEqual(state.returned_discount, state.original_discount)
            self.assertEqual(state.returned_tax, state.original_tax)
