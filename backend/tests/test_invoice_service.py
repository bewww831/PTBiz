from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

import app.models  # noqa: F401
from app.core.exceptions import ConflictError
from app.db.base import Base
from app.models.customer import Customer
from app.models.document_sequence import DocumentSequence
from app.models.sales import Invoice, SalesOrder
from app.models.salesman import Salesman
from app.schemas.sales import InvoiceIssue, SalesOrderCreate
from app.services import invoice_service, sales_order_service
from app.services.document_number_service import next_document_number


@pytest.fixture
def invoice_db(monkeypatch):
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


def make_order(db, customer, salesman=None):
    return sales_order_service.create_order(
        db,
        SalesOrderCreate(
            customer_id=customer.id,
            salesman_id=salesman.id if salesman else None,
            order_date=date(2026, 12, 22),
            discount_type="percentage",
            discount_value="5",
            vat_enabled=True,
            vat_rate="7",
            items=[
                {
                    "item_name": "Service A",
                    "unit_name": "ชิ้น",
                    "quantity": 12,
                    "unit_price": "10",
                },
                {
                    "item_name": "Service B",
                    "unit_name": "ชิ้น",
                    "quantity": 1,
                    "unit_price": "150",
                },
            ],
        ),
    )


def test_issue_and_reissue_returns_one_invoice(invoice_db):
    db = invoice_db
    customer = Customer(code="T-C1", name="Original customer", credit_days=30)
    salesman = Salesman(code="T-S1", name="Test salesman", commission_rate=Decimal("3"))
    db.add_all([customer, salesman])
    db.commit()
    order = make_order(db, customer, salesman)
    data = InvoiceIssue(invoice_date=date(2026, 12, 22))
    issued = invoice_service.issue_invoice(db, order.id, data)
    duplicate = invoice_service.issue_invoice(db, order.id, data)
    assert issued.id == duplicate.id
    assert issued.invoice_number == "INV-202612-0001"
    assert issued.total_amount == Decimal("274.46")
    assert sum(item.line_total for item in issued.items) == issued.total_amount
    assert db.scalar(select(func.count()).select_from(Invoice)) == 1
    assert db.get(SalesOrder, order.id).status == "issued"

    customer.name = "Changed customer"
    salesman.commission_rate = Decimal("5")
    db.commit()
    historical = invoice_service.get_invoice(db, issued.id)
    assert historical.customer_snapshot["name"] == "Original customer"
    assert historical.commission_rate == Decimal("3")

    second = make_order(db, customer, salesman)
    issued2 = invoice_service.issue_invoice(db, second.id, data)
    assert issued2.invoice_number == "INV-202612-0002"


def test_direct_sale_and_invalid_due_date(invoice_db):
    db = invoice_db
    customer = Customer(code="T-C2", name="Test customer", credit_days=30)
    db.add(customer)
    db.commit()
    order = make_order(db, customer)
    with pytest.raises(ValueError):
        invoice_service.issue_invoice(
            db,
            order.id,
            InvoiceIssue(invoice_date=date(2027, 2, 1)),
        )
    assert db.scalar(select(func.count()).select_from(Invoice)) == 0
    assert db.get(SalesOrder, order.id).status == "draft"
    invoice = invoice_service.issue_invoice(
        db,
        order.id,
        InvoiceIssue(invoice_date=date(2026, 12, 22)),
    )
    assert invoice.salesman_id is None
    assert invoice.commission_rate == 0
    assert invoice.due_date == date(2027, 1, 21)


def test_number_counter_rollback_and_monthly_reset(invoice_db):
    db = invoice_db
    assert next_document_number(db, "INV", date(2026, 12, 22)) == "INV-202612-0001"
    db.rollback()
    assert db.scalar(select(func.count()).select_from(DocumentSequence)) == 0
    assert next_document_number(db, "INV", date(2026, 12, 22)) == "INV-202612-0001"
    db.commit()
    assert next_document_number(db, "INV", date(2027, 1, 1)) == "INV-202701-0001"
    assert next_document_number(db, "BILL", date(2026, 12, 22)) == "BILL-202612-0001"
    db.commit()


def test_tampered_draft_is_rejected_without_invoice(invoice_db):
    db = invoice_db
    customer = Customer(code="T-C3", name="Test customer")
    db.add(customer)
    db.commit()
    order = make_order(db, customer)
    row = db.get(SalesOrder, order.id)
    row.subtotal += Decimal("1")
    row.total_amount += Decimal("1")
    db.commit()
    with pytest.raises(ConflictError):
        invoice_service.issue_invoice(
            db, order.id, InvoiceIssue(invoice_date=date(2026, 12, 22))
        )
    assert db.scalar(select(func.count()).select_from(Invoice)) == 0
    assert db.scalar(select(func.count()).select_from(DocumentSequence)) == 0
