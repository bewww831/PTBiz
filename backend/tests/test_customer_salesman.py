from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.db.base import Base
from app.models.customer import Customer
from app.models.salesman import Salesman
from app.schemas.customer import CustomerCreate, CustomerUpdate
from app.schemas.salesman import SalesmanCreate, SalesmanUpdate
from app.services import customer_service, salesman_service


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")

    Base.metadata.create_all(
        engine,
        tables=[Customer.__table__, Salesman.__table__],
    )

    try:
        with Session(engine) as session:
            yield session
    finally:
        engine.dispose()


def test_create_customer(db):
    customer = customer_service.create_customer(
        db,
        CustomerCreate(
            code="CUS-001",
            name="Test Customer",
            credit_days=30,
        ),
    )

    assert customer.id is not None
    assert customer.credit_days == 30
    assert customer.is_active is True


def test_customer_search(db):
    customer_service.create_customer(
        db,
        CustomerCreate(
            code="CUS-002",
            name="Bangkok Plastic",
        ),
    )

    results = customer_service.list_customers(db, search="Bangkok")

    assert len(results) == 1
    assert results[0].code == "CUS-002"


def test_customer_status(db):
    customer = customer_service.create_customer(
        db,
        CustomerCreate(
            code="CUS-003",
            name="Test Customer",
        ),
    )

    customer_service.update_customer(
        db,
        customer.id,
        CustomerUpdate(is_active=False),
    )

    assert customer_service.list_customers(db) == []

    results = customer_service.list_customers(db, include_inactive=True)

    assert len(results) == 1
    assert results[0].is_active is False

    customer_service.update_customer(
        db,
        customer.id,
        CustomerUpdate(is_active=True),
    )

    assert len(customer_service.list_customers(db)) == 1


def test_duplicate_customer_code(db):
    data = CustomerCreate(
        code="CUS-004",
        name="Test Customer",
    )

    customer_service.create_customer(db, data)

    with pytest.raises(ConflictError):
        customer_service.create_customer(db, data)


def test_customer_not_found(db):
    with pytest.raises(NotFoundError):
        customer_service.get_customer(db, uuid4())


def test_invalid_credit_days():
    with pytest.raises(ValidationError):
        CustomerCreate(
            code="CUS-005",
            name="Invalid Customer",
            credit_days=-10,
        )


def test_create_salesman(db):
    salesman = salesman_service.create_salesman(
        db,
        SalesmanCreate(
            code="SLM-001",
            name="Test Salesman",
            region="Northern Region",
            commission_rate=Decimal("3.5"),
        ),
    )

    assert salesman.id is not None
    assert salesman.region == "Northern Region"
    assert salesman.commission_rate == Decimal("3.5")


def test_update_salesman_commission(db):
    salesman = salesman_service.create_salesman(
        db,
        SalesmanCreate(
            code="SLM-002",
            name="Test Salesman",
            commission_rate=Decimal("3"),
        ),
    )

    updated = salesman_service.update_salesman(
        db,
        salesman.id,
        SalesmanUpdate(
            commission_rate=Decimal("5.5"),
        ),
    )

    assert updated.commission_rate == Decimal("5.5")


@pytest.mark.parametrize("rate", ["-1", "101"])
def test_invalid_commission_rate(rate):
    with pytest.raises(ValidationError):
        SalesmanCreate(
            code="SLM-003",
            name="Invalid Salesman",
            commission_rate=Decimal(rate),
        )


def test_salesman_status(db):
    salesman = salesman_service.create_salesman(
        db,
        SalesmanCreate(
            code="SLM-004",
            name="Test Salesman",
        ),
    )

    salesman_service.update_salesman(
        db,
        salesman.id,
        SalesmanUpdate(is_active=False),
    )

    assert salesman_service.list_salesmen(db) == []

    results = salesman_service.list_salesmen(db, include_inactive=True)

    assert len(results) == 1
    assert results[0].is_active is False

    salesman_service.update_salesman(
        db,
        salesman.id,
        SalesmanUpdate(is_active=True),
    )

    assert len(salesman_service.list_salesmen(db)) == 1


def test_duplicate_salesman_code(db):
    data = SalesmanCreate(
        code="SLM-005",
        name="Test Salesman",
    )

    salesman_service.create_salesman(db, data)

    with pytest.raises(ConflictError):
        salesman_service.create_salesman(db, data)
