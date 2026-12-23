"""Isolated service integration tests; never connect to company PostgreSQL."""

from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

import app.models  # noqa: F401
from app.core.exceptions import ConflictError
from app.db.base import Base
from app.models.catalog_item import CatalogItem
from app.models.catalog_item_unit import CatalogItemUnit
from app.models.customer import Customer
from app.models.sales import Invoice, SalesOrder, SalesOrderItem
from app.models.salesman import Salesman
from app.models.unit import Unit
from app.schemas.sales import SalesOrderCreate
from app.services import sales_order_service as service


@pytest.fixture
def order_db():
    engine = create_engine("sqlite:///:memory:")
    try:
        with engine.connect() as conn:
            conn.exec_driver_sql("PRAGMA foreign_keys=ON")
            Base.metadata.create_all(conn)
            conn.commit()
        with Session(engine) as db:
            yield db
    finally:
        engine.dispose()


@pytest.fixture
def customer(order_db):
    row = Customer(code="T-CUS", name="Test customer", credit_days=30)
    order_db.add(row)
    order_db.commit()
    return row


def request_data(customer, **kwargs):
    values = {
        "customer_id": customer.id,
        "order_date": date(2026, 12, 22),
        "items": [
            {
                "item_name": "บริการชุบสีทอง",
                "unit_name": "ชิ้น",
                "quantity": 12,
                "unit_price": "10",
            }
        ],
    }
    values.update(kwargs)
    return SalesOrderCreate(**values)


def test_preview_does_not_write_and_create_draft(order_db, customer):
    data = request_data(
        customer,
        discount_type="percentage",
        discount_value="5",
        vat_enabled=True,
        vat_rate="7",
    )
    preview = service.preview_order(order_db, data)
    assert preview.total_amount == Decimal("121.98")
    assert preview.due_date == date(2027, 1, 21)
    assert order_db.scalar(select(func.count()).select_from(SalesOrder)) == 0
    order = service.create_order(order_db, data)
    assert order.status == "draft"
    assert order.total_amount == preview.total_amount
    assert order.items[0].item_type == "service"
    assert order.items[0].catalog_item_id is None
    assert order_db.scalar(select(func.count()).select_from(Invoice)) == 0
    assert service.get_order(order_db, order.id).items[0].quantity == 12


def test_update_and_delete_draft(order_db, customer):
    order = service.create_order(order_db, request_data(customer))
    updated = service.update_order(
        order_db,
        order.id,
        request_data(
            customer,
            items=[
                {
                    "item_name": "Service B",
                    "unit_name": "ชิ้น",
                    "quantity": 2,
                    "unit_price": "15",
                }
            ],
        ),
    )
    assert updated.order_number == order.order_number
    assert updated.total_amount == Decimal("30.00")
    assert len(updated.items) == 1
    assert updated.items[0].item_name == "Service B"
    service.delete_order(order_db, order.id)
    assert order_db.scalar(select(func.count()).select_from(SalesOrder)) == 0
    assert order_db.scalar(select(func.count()).select_from(SalesOrderItem)) == 0


def test_issued_order_cannot_be_edited_or_deleted(order_db, customer):
    result = service.create_order(order_db, request_data(customer))
    order = order_db.get(SalesOrder, result.id)
    order.status = "issued"
    order_db.commit()
    with pytest.raises(ConflictError):
        service.update_order(order_db, result.id, request_data(customer))
    with pytest.raises(ConflictError):
        service.delete_order(order_db, result.id)


def test_catalogue_packaging_prices_and_owner_validation(order_db, customer):
    pcs = Unit(code="TPCS", name_th="ชิ้น", name_en="Piece")
    dozen = Unit(code="TDOZ", name_th="โหล", name_en="Dozen")
    product = CatalogItem(code="T-PRD", name="Test product", item_type="product")
    other = CatalogItem(code="T-OTH", name="Other product", item_type="product")
    order_db.add_all([pcs, dozen, product, other])
    order_db.flush()
    small = CatalogItemUnit(
        catalog_item_id=product.id,
        unit_id=pcs.id,
        packaging_code="PCS",
        quantity_per_parent=1,
        base_quantity=1,
        selling_price=Decimal("10"),
        is_sellable=True,
    )
    order_db.add(small)
    order_db.flush()
    large = CatalogItemUnit(
        catalog_item_id=product.id,
        unit_id=dozen.id,
        packaging_code="DOZEN",
        parent_item_unit_id=small.id,
        quantity_per_parent=12,
        base_quantity=12,
        selling_price=Decimal("100"),
        is_sellable=True,
    )
    order_db.add(large)
    order_db.commit()
    items = [
        {
            "catalog_item_id": product.id,
            "catalog_item_unit_id": small.id,
            "quantity": 12,
        },
        {
            "catalog_item_id": product.id,
            "catalog_item_unit_id": large.id,
            "quantity": 1,
        },
    ]
    result = service.preview_order(order_db, request_data(customer, items=items))
    assert result.total_amount == Decimal("220.00")
    assert result.items[0].base_quantity == 1
    assert result.items[1].base_quantity == 12
    items[0]["catalog_item_id"] = other.id
    with pytest.raises(ValueError):
        service.preview_order(order_db, request_data(customer, items=items))


def test_negotiated_price_and_inactive_customer(order_db, customer):
    result = service.create_order(
        order_db,
        request_data(
            customer,
            due_date=date(2027, 2, 1),
        ),
    )
    assert result.credit_days == 41
    customer.is_active = False
    order_db.commit()
    with pytest.raises(ValueError):
        service.create_order(order_db, request_data(customer))
    assert order_db.scalar(select(func.count()).select_from(SalesOrder)) == 1


def test_salesman_optional_search_and_invalid_reference(order_db, customer):
    salesman = Salesman(code="T-SLM", name="Test salesman")
    order_db.add(salesman)
    order_db.commit()
    order = service.create_order(
        order_db, request_data(customer, salesman_id=salesman.id)
    )
    assert order.salesman_id == salesman.id
    assert len(service.list_orders(order_db, search="Test customer")) == 1
    assert len(service.list_orders(order_db, status="issued")) == 0
    with pytest.raises(ValueError):
        service.create_order(order_db, request_data(customer, salesman_id=uuid4()))
    assert order_db.scalar(select(func.count()).select_from(SalesOrder)) == 1
