"""Integration checks on real billing tables with projected upstream fixtures.

No connection to the company database is made. Upstream tables omit unrelated
constraints so invoice, payment and customer fixture creation stays isolated.
"""

from datetime import date
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

import pytest
from sqlalchemy import JSON, Column, MetaData, Table, create_engine, func, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError
from app.models.billing_batch import BillingBatch, BillingBatchItem, BillingRun
from app.models.billing_statement import (
    BillingStatement,
    BillingStatementItem,
    BillingStatementReservation,
)
from app.models.customer import Customer
from app.models.document_sequence import DocumentSequence
from app.models.payment import Payment, PaymentAllocation
from app.models.sales import Invoice
from app.models.sales_return import SalesReturn
from app.models.salesman import Salesman
from app.schemas.billing_batch import BatchConfirm, BatchFilters
from app.services import billing_batch_confirmation as svc
from app.services.billing_batch_service import preview_batch

DAY = date(2020, 1, 20)


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    with engine.connect() as conn:
        conn.exec_driver_sql("pragma foreign_keys=ON")
        metadata = MetaData()
        for model in (
            Customer,
            Salesman,
            Invoice,
            Payment,
            PaymentAllocation,
            SalesReturn,
        ):
            table = model.__table__
            Table(
                table.name,
                metadata,
                *(
                    Column(
                        c.name,
                        JSON() if isinstance(c.type, JSONB) else c.type,
                        primary_key=c.primary_key,
                        nullable=not c.primary_key,
                    )
                    for c in table.columns
                ),
            )
        for model in (
            BillingStatement,
            BillingStatementItem,
            BillingStatementReservation,
            BillingRun,
            BillingBatch,
            BillingBatchItem,
            DocumentSequence,
        ):
            model.__table__.to_metadata(metadata)
        metadata.create_all(conn)
        conn.commit()
        with (
            Session(conn) as db,
            patch(
                "app.services.billing_statement_preview_service.get_company_snapshot",
                return_value={"name": "Test"},
            ),
        ):
            db.info["fixture_tables"] = metadata.tables
            yield db
    engine.dispose()


def insert_fixture(db, model, **values):
    table = db.info["fixture_tables"][model.__tablename__]
    db.execute(table.insert().values(**values))


def add_invoice(db, owner=None):
    customer_id = uuid4()
    invoice_id = uuid4()
    insert_fixture(db, Customer, id=customer_id, name="Customer", code="C")
    if owner:
        insert_fixture(db, Salesman, id=owner)
    insert_fixture(
        db,
        Invoice,
        id=invoice_id,
        status="issued",
        total_amount=1000,
        salesman_id=owner,
        customer_id=customer_id,
        invoice_date=DAY,
        due_date=DAY,
        invoice_number=str(invoice_id),
        customer_snapshot={"name": "Customer", "code": "C"},
        salesman_snapshot={"name": "Rep"} if owner else None,
    )
    db.commit()
    return invoice_id, customer_id


def request(db):
    filters = BatchFilters(
        scope="company", period_start=DAY, period_end=DAY, billing_date=DAY
    )
    return BatchConfirm(
        filters=filters,
        preview_token=preview_batch(db, filters).preview_token,
        request_id=uuid4(),
    )


def count(db, model):
    return db.scalar(select(func.count()).select_from(model))


def test_confirmation_replay_carry_and_detail(db):
    add_invoice(db)
    add_invoice(db, uuid4())
    req = request(db)
    result = svc.confirm_batch(db, req)
    assert result.total_amount == Decimal("2000")
    assert len(result.batches) == 2
    assert count(db, BillingStatement) == 2
    assert count(db, BillingStatementReservation) == 2
    assert svc.confirm_batch(db, req) == result
    assert svc.get_run(db, result.id) == result
    assert count(db, BillingRun) == 1
    assert len(svc.list_batches(db, direct_only=True)) == 1
    original = {
        i.invoice_id: i.billing_statement_id
        for b in result.batches
        for i in svc.get_batch(db, b.id).items
    }
    second = svc.confirm_batch(db, request(db))
    assert count(db, BillingStatement) == 2
    assert len(second.batches) == 2
    for b in second.batches:
        for i in svc.get_batch(db, b.id).items:
            assert i.kind == "carry_forward"
            assert i.billing_statement_id == original[i.invoice_id]
    with pytest.raises(ConflictError):
        svc.confirm_batch(db, req.model_copy(update={"due_date": date(2020, 2, 1)}))


def test_stale_payment_rolls_back(db):
    invoice_id, customer_id = add_invoice(db)
    req = request(db)
    payment_id = uuid4()
    insert_fixture(db, Payment, id=payment_id, customer_id=customer_id, status="issued")
    insert_fixture(
        db,
        PaymentAllocation,
        id=uuid4(),
        payment_id=payment_id,
        invoice_id=invoice_id,
        amount=100,
    )
    db.commit()
    with pytest.raises(ConflictError):
        svc.confirm_batch(db, req)
    assert count(db, BillingRun) == 0
    assert count(db, BillingStatement) == 0
    assert svc.confirm_batch(db, request(db)).total_amount == Decimal("900")


def test_all_or_nothing(db):
    add_invoice(db)
    add_invoice(db, uuid4())
    req = request(db)
    original = svc._issue_customer
    n = 0

    def fail_second(*args):
        nonlocal n
        n += 1
        if n == 2:
            raise RuntimeError("failed second customer")
        return original(*args)

    with (
        patch.object(svc, "_issue_customer", side_effect=fail_second),
        pytest.raises(RuntimeError),
    ):
        svc.confirm_batch(db, req)
    for model in (
        BillingRun,
        BillingBatch,
        BillingBatchItem,
        BillingStatement,
        BillingStatementReservation,
        DocumentSequence,
    ):
        assert count(db, model) == 0
    assert svc.confirm_batch(db, req).total_amount == Decimal("2000")


def test_endpoints():
    from fastapi import FastAPI

    from app.api.v1.endpoints.billing_batches import router

    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    paths = app.openapi()["paths"]
    assert "post" in paths["/api/v1/billing-batches/confirm"]
    assert "get" in paths["/api/v1/billing-batches"]
    assert "get" in paths["/api/v1/billing-batches/{batch_id}"]
    assert "get" in paths["/api/v1/billing-batches/runs/{run_id}"]


def test_carried_balance_is_frozen_per_run(db):
    invoice_id, customer_id = add_invoice(db)
    first = svc.confirm_batch(db, request(db))
    payment_id = uuid4()
    insert_fixture(db, Payment, id=payment_id, customer_id=customer_id, status="issued")
    insert_fixture(
        db,
        PaymentAllocation,
        id=uuid4(),
        payment_id=payment_id,
        invoice_id=invoice_id,
        amount=200,
    )
    db.commit()
    second = svc.confirm_batch(db, request(db))
    assert first.total_amount == Decimal("1000")
    assert second.total_amount == Decimal("800")
    before = svc.get_batch(db, first.batches[0].id).items[0]
    after = svc.get_batch(db, second.batches[0].id).items[0]
    assert before.outstanding_amount == Decimal("1000")
    assert after.outstanding_amount == Decimal("800")
    assert before.billing_statement_id == after.billing_statement_id
    assert after.kind == "carry_forward"


def test_revalidates_after_lock(db):
    add_invoice(db)
    req = request(db)
    first = preview_batch(db, req.filters)
    changed = first.model_copy(update={"preview_token": "0" * 64})
    with (
        patch.object(svc, "preview_batch", side_effect=[first, changed]) as preview,
        pytest.raises(ConflictError),
    ):
        svc.confirm_batch(db, req)
    assert preview.call_count == 2
    assert count(db, BillingRun) == 0
    assert count(db, BillingStatement) == 0
