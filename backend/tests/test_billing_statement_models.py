"""Metadata checks; these tests never connect to the company database."""

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, UniqueConstraint

import app.models  # noqa: F401
from app.db.base import Base
from app.models.billing_statement import (
    BillingStatement,
    BillingStatementItem,
    BillingStatementReservation,
)


def test_statement_registered_and_snapshot_money():
    table = BillingStatement.__table__
    assert Base.metadata.tables["billing_statements"] is table
    assert table.c.billing_statement_number.unique
    assert table.c.billing_statement_number.nullable
    assert table.c.request_id.unique
    assert table.c.total_amount.type.precision == 20
    assert table.c.total_amount.type.scale == 2
    assert not table.c.customer_snapshot.nullable
    assert not table.c.company_snapshot.nullable
    assert {fk.target_fullname for fk in table.foreign_keys} == {"customers.id"}


def test_statement_item_snapshot_and_membership():
    table = BillingStatementItem.__table__
    assert Base.metadata.tables["billing_statement_items"] is table
    for field in (
        "original_total_amount",
        "total_returned_amount",
        "total_paid_amount",
        "outstanding_amount",
    ):
        assert table.c[field].type.precision == 20
        assert table.c[field].type.scale == 2
        assert not table.c[field].nullable
    assert any(
        isinstance(constraint, UniqueConstraint)
        and set(constraint.columns.keys()) == {"billing_statement_id", "invoice_id"}
        for constraint in table.constraints
    )
    assert any(
        isinstance(constraint, CheckConstraint)
        and constraint.name == "ck_billing_statement_items_amounts"
        for constraint in table.constraints
    )


def test_one_active_claim_per_invoice():
    table = BillingStatementReservation.__table__
    assert Base.metadata.tables["billing_statement_reservations"] is table
    assert list(table.primary_key.columns.keys()) == ["invoice_id"]
    assert {fk.target_fullname for fk in table.foreign_keys} == {
        "billing_statement_items.invoice_id",
        "billing_statement_items.billing_statement_id",
    }
    assert (
        len(
            [
                constraint
                for constraint in table.constraints
                if isinstance(constraint, ForeignKeyConstraint)
            ]
        )
        == 1
    )
    assert all(fk.ondelete == "RESTRICT" for fk in table.foreign_keys)
