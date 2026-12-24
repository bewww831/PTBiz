"""Verify the payment schema is registered without accessing a live DB."""

from sqlalchemy import CheckConstraint, UniqueConstraint

import app.models  # noqa: F401
from app.db.base import Base
from app.models.payment import Payment, PaymentAllocation


def test_payment_table_registered():
    assert Base.metadata.tables["payments"] is Payment.__table__
    assert Payment.__table__.c.total_amount.type.precision == 20
    assert Payment.__table__.c.total_amount.type.scale == 2
    assert Payment.__table__.c.payment_number.unique
    assert Payment.__table__.c.request_id.unique
    assert Payment.__table__.c.customer_snapshot.nullable is False
    assert Payment.__table__.c.company_snapshot.nullable is False
    assert {fk.target_fullname for fk in Payment.__table__.foreign_keys} == {
        "customers.id"
    }
    checks = {
        constraint.name
        for constraint in Payment.__table__.constraints
        if isinstance(constraint, CheckConstraint)
    }
    assert checks == {
        "ck_payments_status",
        "ck_payments_method",
        "ck_payments_positive_amount",
        "ck_payments_cancellation",
    }


def test_payment_allocation_table_registered():
    table = PaymentAllocation.__table__
    assert Base.metadata.tables["payment_allocations"] is table
    assert table.c.amount.type.precision == 20
    assert table.c.amount.type.scale == 2
    assert {fk.target_fullname for fk in table.foreign_keys} == {
        "payments.id",
        "invoices.id",
    }
    assert all(fk.ondelete == "RESTRICT" for fk in table.foreign_keys)
    assert any(
        isinstance(constraint, UniqueConstraint)
        and set(constraint.columns.keys()) == {"payment_id", "invoice_id"}
        for constraint in table.constraints
    )
    assert any(
        isinstance(constraint, CheckConstraint)
        and constraint.name == "ck_payment_allocations_positive_amount"
        for constraint in table.constraints
    )
