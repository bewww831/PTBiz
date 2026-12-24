from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.services.batch_collection_pdf import collection_rows


def sample():
    customer = uuid4()
    items = [
        SimpleNamespace(
            invoice_id=uuid4(),
            customer_id=customer,
            invoice_date=date(2026, 12, 1),
            invoice_number=str(i),
            customer_snapshot={"name": "Test", "billing_address": "Bangkok"},
            outstanding_amount=Decimal("10.25"),
            statement_status="issued",
        )
        for i in range(2)
    ]
    return SimpleNamespace(
        items=items, invoice_count=2, customer_count=1, total_amount=Decimal("20.50")
    )


def test_group_customer():
    assert collection_rows(sample()) == [
        ("Test", "Bangkok", [date(2026, 12, 1)], Decimal("20.50"))
    ]


def test_reject_cancelled():
    batch = sample()
    batch.items[0].statement_status = "cancelled"
    with pytest.raises(ValueError):
        collection_rows(batch)


def test_reject_duplicate():
    batch = sample()
    batch.items[1].invoice_id = batch.items[0].invoice_id
    with pytest.raises(ValueError):
        collection_rows(batch)


def test_reject_wrong_total():
    batch = sample()
    batch.total_amount = Decimal("20.51")
    with pytest.raises(ValueError):
        collection_rows(batch)
