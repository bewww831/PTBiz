from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest

from app.services.dashboard_calculation import (
    ProductMovement,
    SalesMovement,
    aggregate_sales,
    rank_products,
    validate_period,
)

D = Decimal
DAY = date(2026, 12, 1)


def test_sales_returns_direct_and_renamed_salesman():
    salesman = uuid4()
    totals, trend, rows, granularity = aggregate_sales(
        DAY,
        date(2026, 12, 3),
        [
            SalesMovement(DAY, D("1000.01"), False, salesman, "Old"),
            SalesMovement(date(2026, 12, 2), D("200.01"), True, salesman, "New"),
            SalesMovement(DAY, D("500"), False, None, "Direct company"),
        ],
    )
    assert totals.sales == D("1500.01")
    assert totals.returns == D("200.01")
    assert totals.net_sales == D("1300")
    assert totals.invoice_count == 2 and totals.return_count == 1
    assert len(rows) == 2 and rows[0].name == "New"
    assert rows[0].net_sales == D("800")
    assert rows[1].salesman_id is None
    assert [r.net_sales for r in trend] == [D("1500.01"), D("-200.01"), D("0")]
    assert granularity == "day"


def test_monthly_buckets_and_empty():
    totals, trend, rows, granularity = aggregate_sales(
        date(2026, 1, 1), date(2026, 12, 31), []
    )
    assert len(trend) == 12 and not rows
    assert totals.net_sales == D("0") and granularity == "month"


def test_product_combines_units_but_not_unrelated_ids():
    a, b = uuid4(), uuid4()
    rows = rank_products(
        [
            ProductMovement(a, "A", "Tray", D("200")),
            ProductMovement(a, "A", "Tray", D("500")),
            ProductMovement(a, "A", "Tray", D("-100")),
            ProductMovement(b, "B", "Tray", D("100")),
        ]
    )
    assert [r.net_sales for r in rows] == [D("600"), D("100")]


@pytest.mark.parametrize(
    "start,end",
    [
        (DAY, date(2026, 11, 30)),
        (date(2025, 1, 1), DAY),
    ],
)
def test_invalid_dates(start, end):
    with pytest.raises(ValueError):
        validate_period(start, end)


def test_return_only_period_may_be_negative():
    totals, _, _, _ = aggregate_sales(
        DAY, DAY, [SalesMovement(DAY, D("22.20"), True, None, "Direct company")]
    )
    assert totals.net_sales == D("-22.20")
