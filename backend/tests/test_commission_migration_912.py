"""Run in a disposable PostgreSQL test database ONLY; isolated rollback schema."""

from importlib.util import module_from_spec, spec_from_file_location
from os import getenv
from pathlib import Path
from uuid import uuid4

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

URL = getenv("PTBIZ_COMMISSION_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not URL, reason="Set a disposable PostgreSQL test database URL"
)


def test_migration_and_transactional_events():
    path = (
        Path(__file__).resolve().parents[1]
        / "alembic/versions/d912c0a55101_commission_ledger.py"
    )
    spec = spec_from_file_location("commission_migration_912", path)
    migration = module_from_spec(spec)
    spec.loader.exec_module(migration)
    engine = sa.create_engine(URL)
    schema = "comm_test_" + uuid4().hex
    try:
        with engine.connect() as conn:
            tx = conn.begin()
            try:
                conn.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
                conn.exec_driver_sql(f'SET LOCAL search_path TO "{schema}"')
                conn.exec_driver_sql("""
                    CREATE TABLE invoices (
                    id uuid PRIMARY KEY, salesman_id uuid, status text,
                    invoice_date date, total_amount numeric(20,2),
                    tax_amount numeric(20,2),
                    commission_rate numeric(7,4))
                """)
                conn.exec_driver_sql("""
                    CREATE TABLE sales_returns (
                    id uuid PRIMARY KEY, invoice_id uuid REFERENCES invoices(id),
                    status text,
                    return_date date, total_amount numeric(20,2),
                    tax_amount numeric(20,2))
                """)
                old, new, direct, rep, ret = (uuid4() for _ in range(5))

                def add_invoice(i, salesman):
                    conn.execute(
                        sa.text("""
                        INSERT INTO invoices VALUES
                        (:id,:rep,'issued','2026-12-01',10700,700,3)
                    """),
                        {"id": i, "rep": salesman},
                    )

                add_invoice(old, rep)
                with Operations.context(MigrationContext.configure(conn)):
                    migration.upgrade()
                assert (
                    conn.scalar(sa.text("SELECT count(*) FROM commission_baselines"))
                    == 1
                )
                add_invoice(new, rep)
                add_invoice(direct, None)
                assert (
                    conn.scalar(sa.text("SELECT count(*) FROM commission_entries")) == 2
                )
                conn.execute(
                    sa.text(
                        "INSERT INTO sales_returns VALUES "
                        "(:id,:inv,'issued','2026-12-02',1070,70)"
                    ),
                    {"id": ret, "inv": new},
                )
                assert (
                    conn.scalar(
                        sa.text(
                            "SELECT sum(commission_delta) FROM commission_entries "
                            "WHERE invoice_id=:id"
                        ),
                        {"id": new},
                    )
                    == 270
                )
                conn.execute(
                    sa.text("UPDATE sales_returns SET status='cancelled' WHERE id=:id"),
                    {"id": ret},
                )
                assert (
                    conn.scalar(
                        sa.text(
                            "SELECT sum(commission_delta) FROM commission_entries "
                            "WHERE invoice_id=:id"
                        ),
                        {"id": new},
                    )
                    == 300
                )
                conn.execute(
                    sa.text("UPDATE invoices SET status='cancelled' WHERE id=:id"),
                    {"id": new},
                )
                assert (
                    conn.scalar(
                        sa.text(
                            "SELECT sum(commission_delta) FROM commission_entries "
                            "WHERE invoice_id=:id"
                        ),
                        {"id": new},
                    )
                    == 0
                )
                conn.execute(
                    sa.text("UPDATE invoices SET status='cancelled' WHERE id=:id"),
                    {"id": new},
                )
                assert (
                    conn.scalar(
                        sa.text(
                            "SELECT count(*) FROM commission_entries "
                            "WHERE invoice_id=:id"
                        ),
                        {"id": new},
                    )
                    == 4
                )
                with pytest.raises(sa.exc.DBAPIError), conn.begin_nested():
                    conn.execute(
                        sa.text("DELETE FROM commission_entries WHERE invoice_id=:id"),
                        {"id": new},
                    )
                with pytest.raises(sa.exc.DBAPIError), conn.begin_nested():
                    conn.execute(
                        sa.text(
                            "SELECT ptbiz_commission_event(:id, :key, 'sale', "
                            "'2026-12-01', 1)"
                        ),
                        {"id": new, "key": f"sale:{new}"},
                    )
            finally:
                tx.rollback()
    finally:
        engine.dispose()
