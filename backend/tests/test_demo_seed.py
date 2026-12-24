"""No test connects to local PTBiz/PostgreSQL or runs the reset CLI."""

from collections import Counter
from unittest.mock import Mock, patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from scripts.demo_seed import backup_database, guard_url, seed_records, verify_seed
from scripts.demo_seed_data import CUSTOMERS, PRODUCTS, SALESMEN, SERVICES, order_specs


def test_fixture_counts():
    specs = list(order_specs())
    assert (len(CUSTOMERS), len(SALESMEN), len(PRODUCTS), len(SERVICES)) == (
        12,
        4,
        10,
        3,
    )
    assert Counter(x["owner"] for x in specs) == {0: 6, 1: 6, 2: 5, 3: 5, None: 8}
    assert Counter(x["order_date"].month for x in specs) == {11: 15, 12: 15}
    assert {x["customer"] for x in specs} == set(range(12))
    assert {x["order_date"].year for x in specs} == {2026}
    assert max(x["order_date"].isoformat() for x in specs) <= "2026-12-24"
    assert len({x["owner"] for x in specs if x["customer"] == 0}) >= 2
    assert {qty for product in PRODUCTS for qty in (product.dozens_per_box,)} == {
        6,
        9,
        12,
    }
    assert {product.boxes_per_bundle for product in PRODUCTS} == {2, 4}
    assert {i for x in specs for i, _, _ in x["lines"]} == set(range(13))


@pytest.fixture
def local_env(monkeypatch):
    for key in ("APP_ENV", "ENVIRONMENT", "PTBIZ_ENV"):
        monkeypatch.delenv(key, raising=False)


@pytest.mark.parametrize(
    "url",
    [
        "postgresql+psycopg://ptbiz:pw@127.0.0.1:5432/ptbiz",
        "postgresql://ptbiz:pw@localhost/ptbiz_demo",
    ],
)
def test_allow_local_url(local_env, url):
    guard_url(make_url(url))


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://ptbiz:pw@remote.example/ptbiz",
        "postgresql://ptbiz:pw@localhost/production",
        "postgresql://ptbiz:pw@localhost:15432/ptbiz",
        "sqlite:///ptbiz",
        "postgresql://ptbiz:pw@localhost/ptbiz?host=remote.example",
    ],
)
def test_reject_unsafe_url(local_env, url):
    with pytest.raises(RuntimeError):
        guard_url(make_url(url))


def test_reject_production_environment(local_env, monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(RuntimeError):
        guard_url(make_url("postgresql://ptbiz:pw@localhost/ptbiz"))


def test_backup_mismatch_aborts(tmp_path):
    conn = Mock()
    conn.execute.return_value.scalar_one.return_value = "123"
    with (
        patch("scripts.demo_seed.subprocess.check_output", return_value="456"),
        patch("scripts.demo_seed.subprocess.run") as run,
    ):
        with pytest.raises(RuntimeError, match="cluster"):
            backup_database(
                conn, make_url("postgresql://ptbiz:pw@localhost/ptbiz"), tmp_path
            )
        run.assert_not_called()
    assert not list(tmp_path.iterdir())


def test_backup_failure_never_leaves_valid_archive(tmp_path):
    conn = Mock()
    conn.execute.return_value.scalar_one.return_value = "123"
    with (
        patch("scripts.demo_seed.subprocess.check_output", return_value="123"),
        patch(
            "scripts.demo_seed.subprocess.run", side_effect=RuntimeError("failed dump")
        ),
    ):
        with pytest.raises(RuntimeError):
            backup_database(
                conn, make_url("postgresql://ptbiz:pw@localhost/ptbiz"), tmp_path
            )
    assert not list(tmp_path.iterdir())


def test_actual_models_and_services_rollback():
    """Run in the user's full repository with real ORM mappings and services."""
    import app.models  # noqa: F401
    from app.db.base import Base

    engine = create_engine("sqlite:///:memory:")
    try:
        with engine.connect() as conn:
            conn.exec_driver_sql("PRAGMA foreign_keys=ON")
            Base.metadata.create_all(conn)
            conn.commit()
            # Explicit BEGIN avoids SQLite legacy transaction/savepoint quirks.
            conn.exec_driver_sql("BEGIN")
            with Session(bind=conn, join_transaction_mode="create_savepoint") as db:
                seed_records(db)
                verify_seed(db)
                db.commit()
            conn.rollback()
            for name in (
                "customers",
                "salesmen",
                "catalog_items",
                "sales_orders",
                "units",
            ):
                count = conn.exec_driver_sql(
                    f'SELECT count(*) FROM "{name}"'
                ).scalar_one()
                assert count == 0
    finally:
        engine.dispose()


def test_outer_transaction_contains_service_commits():
    """The service pattern commits savepoints, not the outer transaction."""
    engine = create_engine("sqlite:///:memory:")
    try:
        with engine.connect() as conn:
            conn.exec_driver_sql("CREATE TABLE demo (id integer primary key)")
            conn.exec_driver_sql("INSERT INTO demo VALUES (1)")
            conn.commit()
            conn.exec_driver_sql("BEGIN")
            conn.exec_driver_sql("DELETE FROM demo")
            with Session(bind=conn, join_transaction_mode="create_savepoint") as db:
                db.connection().exec_driver_sql("INSERT INTO demo VALUES (2)")
                db.commit()
                db.connection().exec_driver_sql("INSERT INTO demo VALUES (3)")
                db.commit()
            conn.rollback()
            assert list(conn.exec_driver_sql("SELECT id FROM demo").scalars()) == [1]
    finally:
        engine.dispose()
