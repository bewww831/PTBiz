"""Isolated return service integration tests using temporary SQLite."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

import app.models  # noqa: F401
from app.core.exceptions import ConflictError, NotFoundError
from app.db.base import Base
from app.models.customer import Customer
from app.models.document_sequence import DocumentSequence
from app.models.sales import Invoice
from app.models.sales_return import SalesReturn, SalesReturnItem
from app.schemas.sales import InvoiceIssue, SalesOrderCreate
from app.schemas.sales_return import (
    ReturnPreviewRequest,
    SalesReturnCancel,
    SalesReturnCreate,
)
from app.services import invoice_service, sales_order_service
from app.services import sales_return_service as service

DAY = date(2025, 1, 10)
D = Decimal


@pytest.fixture
def return_db(monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    monkeypatch.setattr(
        invoice_service, "get_company_snapshot", lambda: {"name": "Test company"}
    )
    try:
        with engine.connect() as conn:
            conn.exec_driver_sql("PRAGMA foreign_keys=ON")
            Base.metadata.create_all(conn)
            conn.commit()
        with Session(engine) as db:
            yield db
    finally:
        engine.dispose()


def make_invoice(db: Session):
    customer = Customer(
        code=f"T-{uuid4().hex[:12]}", name="Original customer", credit_days=30
    )
    db.add(customer)
    db.commit()
    order = sales_order_service.create_order(
        db,
        SalesOrderCreate(
            customer_id=customer.id,
            order_date=DAY,
            discount_type="percentage",
            discount_value="5",
            vat_enabled=True,
            vat_rate="7",
            items=[
                {
                    "item_name": "Service A",
                    "unit_name": "ชิ้น",
                    "quantity": 10,
                    "unit_price": "100",
                },
                {
                    "item_name": "Service B",
                    "unit_name": "โหล",
                    "quantity": 3,
                    "unit_price": "10",
                },
            ],
        ),
    )
    invoice = invoice_service.issue_invoice(
        db, order.id, InvoiceIssue(invoice_date=DAY)
    )
    return invoice


def request(invoice, quantity=2, **overrides):
    data = {
        "invoice_id": invoice.id,
        "return_date": DAY,
        "reason": "Damaged item",
        "items": [{"invoice_item_id": invoice.items[0].id, "quantity": quantity}],
    }
    data.update(overrides)
    return ReturnPreviewRequest(**data)


def confirmation(db, data, request_id=None):
    preview = service.preview_return(db, data)
    return SalesReturnCreate(
        **data.model_dump(),
        request_id=request_id or uuid4(),
        preview_token=preview.preview_token,
    )


def count(db, model):
    return db.scalar(select(func.count()).select_from(model))


def test_partial_return_preserves_invoice(return_db):
    db = return_db
    invoice = make_invoice(db)
    data = request(invoice)
    preview = service.preview_return(db, data)
    assert preview.subtotal == D("200.00")
    assert preview.discount_amount == D("10.00")
    assert preview.tax_amount == D("13.30")
    assert preview.total_amount == D("203.30")
    assert count(db, SalesReturn) == 0
    assert count(db, SalesReturnItem) == 0
    assert count(db, Invoice) == 1

    record = service.create_return(db, confirmation(db, data))
    assert record.total_amount == preview.total_amount
    assert record.return_number == "RET-202501-0001"
    assert record.items[0].quantity == 2
    assert record.items[0].unit_name == invoice.items[0].unit_name
    assert count(db, Invoice) == 1
    historical = invoice_service.get_invoice(db, invoice.id)
    for field in (
        "invoice_number",
        "status",
        "subtotal",
        "discount_amount",
        "tax_amount",
        "total_amount",
        "customer_snapshot",
    ):
        assert getattr(historical, field) == getattr(invoice, field)
    assert [
        (item.id, item.quantity, item.unit_price, item.line_total)
        for item in historical.items
    ] == [
        (item.id, item.quantity, item.unit_price, item.line_total)
        for item in invoice.items
    ]
    available = service.get_availability(db, invoice.id)
    assert available.items[0].remaining_quantity == 8
    assert available.items[1].remaining_quantity == 3
    assert available.total_returned_amount == record.total_amount
    assert available.adjusted_invoice_amount == invoice.total_amount - D("203.30")


def test_duplicate_retry_and_request_id_conflict(return_db):
    db = return_db
    invoice = make_invoice(db)
    data = request(invoice)
    payload = confirmation(db, data)
    first = service.create_return(db, payload)
    duplicate = service.create_return(db, payload)
    assert first.id == duplicate.id
    assert first.return_number == duplicate.return_number
    assert count(db, SalesReturn) == 1
    assert count(db, SalesReturnItem) == 1
    with pytest.raises(ConflictError):
        service.create_return(
            db, payload.model_copy(update={"reason": "Changed reason"})
        )
    assert count(db, SalesReturn) == 1
    sequence = db.get(DocumentSequence, ("RET", "202501"))
    assert sequence.last_number == 1


def test_over_return_and_cross_invoice_item_rejected(return_db):
    db = return_db
    invoice = make_invoice(db)
    other = make_invoice(db)
    service.create_return(db, confirmation(db, request(invoice, 8)))
    over = request(invoice, 3)
    with pytest.raises(ValueError):
        service.create_return(
            db, SalesReturnCreate(**over.model_dump(), request_id=uuid4())
        )
    foreign = request(
        invoice,
        items=[{"invoice_item_id": other.items[0].id, "quantity": 1}],
    )
    with pytest.raises(ValueError):
        service.create_return(
            db, SalesReturnCreate(**foreign.model_dump(), request_id=uuid4())
        )
    assert count(db, SalesReturn) == 1
    assert count(db, SalesReturnItem) == 1
    assert service.get_availability(db, invoice.id).items[0].remaining_quantity == 2


def test_stale_preview_rejected_before_writing(return_db):
    db = return_db
    invoice = make_invoice(db)
    old = confirmation(db, request(invoice, 2))
    service.create_return(db, confirmation(db, request(invoice, 1)))
    with pytest.raises(ConflictError, match="preview"):
        service.create_return(db, old)
    assert count(db, SalesReturn) == 1
    assert db.get(DocumentSequence, ("RET", "202501")).last_number == 1
    fresh = confirmation(db, request(invoice, 2))
    record = service.create_return(db, fresh)
    assert record.return_number == "RET-202501-0002"


def test_cancel_releases_credit_and_quantity(return_db):
    db = return_db
    invoice = make_invoice(db)
    payload = confirmation(db, request(invoice, 2))
    first = service.create_return(db, payload)
    cancel_data = SalesReturnCancel(reason="Incorrect entry")
    cancelled = service.cancel_return(db, first.id, cancel_data)
    assert cancelled.status == "cancelled"
    assert cancelled.cancelled_at is not None
    assert cancelled.cancellation_reason == cancel_data.reason
    assert service.cancel_return(db, first.id, cancel_data).id == first.id
    assert service.create_return(db, payload).status == "cancelled"
    with pytest.raises(ConflictError):
        service.cancel_return(
            db, first.id, SalesReturnCancel(reason="Different reason")
        )
    available = service.get_availability(db, invoice.id)
    assert available.adjusted_invoice_amount == invoice.total_amount
    assert available.total_returned_amount == D("0.00")
    assert available.items[0].remaining_quantity == 10
    second = service.create_return(db, confirmation(db, request(invoice, 10)))
    assert second.return_number == "RET-202501-0002"
    assert count(db, SalesReturn) == 2
    assert len(service.list_returns(db, status="issued")) == 1
    assert len(service.list_returns(db, status="cancelled")) == 1


def test_full_return_reconciles_to_original_satangs(return_db):
    db = return_db
    invoice = make_invoice(db)
    first = service.create_return(db, confirmation(db, request(invoice, 3)))
    final_request = request(
        invoice,
        items=[
            {"invoice_item_id": invoice.items[0].id, "quantity": 7},
            {"invoice_item_id": invoice.items[1].id, "quantity": 3},
        ],
    )
    final = service.create_return(db, confirmation(db, final_request))
    for field in ("subtotal", "discount_amount", "tax_amount", "total_amount"):
        assert getattr(first, field) + getattr(final, field) == getattr(invoice, field)
    available = service.get_availability(db, invoice.id)
    assert available.adjusted_invoice_amount == D("0.00")
    assert all(item.remaining_quantity == 0 for item in available.items)


def test_history_reads_original_customer_and_searches(return_db):
    db = return_db
    invoice = make_invoice(db)
    record = service.create_return(db, confirmation(db, request(invoice)))
    customer = db.get(Customer, invoice.customer_id)
    customer.name = "Changed customer"
    db.commit()
    history = service.get_return(db, record.id)
    assert history.customer_name == "Original customer"
    assert [r.id for r in service.list_returns(db, search="Original")] == [record.id]
    assert [r.id for r in service.list_returns(db, invoice_id=invoice.id)] == [
        record.id
    ]
    assert service.list_returns(db, search="Changed customer") == []
    assert service.list_returns(db, date_from=DAY + timedelta(days=1)) == []


def test_bad_date_and_unknown_return_rejected(return_db):
    db = return_db
    invoice = make_invoice(db)
    for invalid_day in (
        DAY - timedelta(days=1),
        datetime.now(service.THAILAND_TIME).date() + timedelta(days=1),
    ):
        data = request(invoice, return_date=invalid_day)
        with pytest.raises(ValueError):
            service.create_return(
                db, SalesReturnCreate(**data.model_dump(), request_id=uuid4())
            )
    with pytest.raises(NotFoundError):
        service.get_return(db, uuid4())
    assert count(db, SalesReturn) == 0
