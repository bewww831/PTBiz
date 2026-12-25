"""Cross-module calculations using actual PTBiz pure services, no DB."""

from datetime import date
from decimal import Decimal
from random import Random
from uuid import uuid4

import pytest

from app.services.commission_calculation import calculate_commission
from app.services.receivable_calculation import calculate_receivable
from app.services.return_calculation import ReturnLineInput, calculate_return
from app.services.sales_calculation import PricedLine, calculate_sale

D = Decimal
DAY = date(2025, 1, 10)


def test_sale_return_receipt_and_commission_reconcile():
    sale = calculate_sale(
        [PricedLine(10, D("1000"))],
        discount_type="percentage",
        discount_value=D("10"),
        vat_enabled=True,
        vat_rate=D("7"),
    )
    assert sale.total_amount == D("9630")
    assert sale.tax_amount == D("630")
    line = sale.lines[0]
    ret = calculate_return(
        [
            ReturnLineInput(
                uuid4(),
                10,
                line.line_subtotal,
                line.allocated_discount,
                line.allocated_tax,
                2,
            )
        ]
    )
    assert ret.total_amount == D("1926")
    assert ret.tax_amount == D("126")

    def calculate(paid):
        position = calculate_receivable(
            original_total_amount=sale.total_amount,
            total_returned_amount=ret.total_amount,
            total_paid_amount=paid,
            invoice_status="issued",
            due_date=DAY,
            as_of=DAY,
        )
        commission = calculate_commission(
            original_total=sale.total_amount,
            original_tax=sale.tax_amount,
            returned_total=ret.total_amount,
            returned_tax=ret.tax_amount,
            paid_total=paid,
            commission_rate=D("3"),
            invoice_status="issued",
        )
        return position, commission

    for paid, balance in [
        (D("0"), D("7704")),
        (D("4000"), D("3704")),
        (D("7704"), D("0")),
    ]:
        position, commission = calculate(paid)
        assert position.outstanding_amount == balance
        assert commission.sales_commission_ex_vat == D("216")
    with pytest.raises(ValueError):
        calculate(D("7704.01"))


@pytest.mark.parametrize("seed", range(20))
def test_partitioning_all_returns_reconciles_to_satang(seed):
    rng = Random(seed)
    qty = rng.randint(2, 30)
    sale = calculate_sale(
        [PricedLine(qty, D(rng.randint(1, 50000)) / 100)],
        discount_type="percentage",
        discount_value=D(rng.randint(0, 30)),
        vat_enabled=True,
        vat_rate=D("7"),
    )
    line = sale.lines[0]
    previous_qty = 0
    gross = discount = tax = total = D("0")
    identifier = uuid4()
    while previous_qty < qty:
        amount = rng.randint(1, qty - previous_qty)
        ret = calculate_return(
            [
                ReturnLineInput(
                    identifier,
                    qty,
                    line.line_subtotal,
                    line.allocated_discount,
                    line.allocated_tax,
                    amount,
                    previous_qty,
                    gross,
                    discount,
                    tax,
                )
            ]
        )
        previous_qty += amount
        gross += ret.subtotal
        discount += ret.discount_amount
        tax += ret.tax_amount
        total += ret.total_amount
    assert previous_qty == qty
    assert total == sale.total_amount
    assert gross == sale.subtotal
    assert discount == sale.discount_amount
    assert tax == sale.tax_amount
    balance = calculate_receivable(
        original_total_amount=sale.total_amount,
        total_returned_amount=total,
        total_paid_amount=D("0"),
        invoice_status="issued",
        due_date=DAY,
        as_of=DAY,
    )
    assert balance.outstanding_amount == 0
