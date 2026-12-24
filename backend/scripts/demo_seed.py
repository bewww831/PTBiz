"""Offline local development reset. No deletion unless --apply and confirmation."""

import argparse
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from scripts.demo_seed_data import CUSTOMERS, PRODUCTS, SALESMEN, SERVICES, order_specs

RESET_TABLES = (
    "billing_batch_items",
    "billing_batches",
    "billing_runs",
    "billing_statement_reservations",
    "billing_statement_items",
    "billing_statements",
    "payment_allocations",
    "payments",
    "sales_return_items",
    "sales_returns",
    "invoice_items",
    "invoices",
    "sales_order_items",
    "sales_orders",
    "catalog_item_units",
    "catalog_items",
    "customers",
    "salesmen",
    "document_sequences",
)
KEEP_TABLES = {"alembic_version", "units", "categories"}
CONTAINER = "ptbiz-postgres"
HEAD = "b97d41a0c352"


def guard_url(url):
    if (
        url.get_backend_name() != "postgresql"
        or url.host not in {"127.0.0.1", "localhost", "::1"}
        or (url.port or 5432) != 5432
        or url.database not in {"ptbiz", "ptbiz_demo"}
        or not url.username
        or url.query
    ):
        raise RuntimeError(
            "Only local PostgreSQL ptbiz/ptbiz_demo on port 5432 is allowed."
        )
    for key in ("APP_ENV", "ENVIRONMENT", "PTBIZ_ENV"):
        if os.environ.get(key, "").lower() not in (
            "",
            "development",
            "dev",
            "local",
            "test",
        ):
            raise RuntimeError(f"{key} is not a development environment.")


def check_schema(conn):
    if conn.execute(text("SELECT current_schema()")).scalar_one() != "public":
        raise RuntimeError("Expected PostgreSQL public schema.")
    actual = set(inspect(conn).get_table_names(schema="public"))
    expected = set(RESET_TABLES) | KEEP_TABLES
    if actual != expected:
        raise RuntimeError(
            f"Unexpected schema: missing={sorted(expected - actual)}, "
            f"extra={sorted(actual - expected)}. No reset performed."
        )
    revisions = list(
        conn.execute(text("SELECT version_num FROM public.alembic_version")).scalars()
    )
    if revisions != [HEAD]:
        raise RuntimeError(f"Expected Phase 9.7 migration {HEAD}; found {revisions}.")
    if conn.execute(text("SELECT current_database()")).scalar_one() not in {
        "ptbiz",
        "ptbiz_demo",
    }:
        raise RuntimeError("Unexpected active database.")


def ensure_offline(conn):
    others = conn.execute(
        text(
            "SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() "
            "AND pid<>pg_backend_pid() AND backend_type='client backend'"
        )
    ).scalar_one()
    if others:
        raise RuntimeError(
            "Other database sessions detected. Stop the backend "
            "and disconnect DBeaver first."
        )


def count_rows(conn, table):
    if table not in set(RESET_TABLES) | KEEP_TABLES:
        raise ValueError("Unlisted table")
    return conn.execute(text(f'SELECT count(*) FROM public."{table}"')).scalar_one()


def snapshot_identity(conn):
    return str(
        conn.execute(
            text("SELECT system_identifier::text FROM pg_control_system()")
        ).scalar_one()
    )


def backup_database(conn, url, directory: Path):
    """Use binary file output (safe on Windows PowerShell), not redirection."""
    identity = snapshot_identity(conn)
    command = ["docker", "exec", "-i", CONTAINER]
    container_id = subprocess.check_output(
        command
        + [
            "psql",
            "-w",
            "-X",
            "-A",
            "-t",
            "-U",
            url.username,
            "-d",
            url.database,
            "-c",
            "SELECT system_identifier::text FROM pg_control_system()",
        ],
        text=True,
    ).strip()
    if not identity or container_id != identity:
        raise RuntimeError(
            "Docker container does not match the configured database cluster."
        )
    directory = directory.expanduser().resolve()
    repo = Path(__file__).resolve().parents[2]
    if directory.is_relative_to(repo):
        raise RuntimeError("Keep database backups outside the Git repository.")
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    path = directory / f"{url.database}-before-demo-{stamp}.dump"
    partial = path.with_suffix(".partial")
    try:
        with partial.open("xb") as stream:
            subprocess.run(
                command
                + ["pg_dump", "-w", "-U", url.username, "-d", url.database, "-Fc"],
                stdout=stream,
                check=True,
            )
        if partial.stat().st_size < 100:
            raise RuntimeError("Backup file is unexpectedly small.")
        with partial.open("rb") as stream:
            subprocess.run(
                command + ["pg_restore", "--list"],
                stdin=stream,
                stdout=subprocess.DEVNULL,
                check=True,
            )
        partial.rename(path)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    return path


def seed_records(db: Session):
    # Service commits are contained by the caller's outer database transaction.
    from sqlalchemy import select

    from app.models.catalog_item import CatalogItem
    from app.models.catalog_item_unit import CatalogItemUnit
    from app.models.unit import Unit
    from app.schemas.customer import CustomerCreate
    from app.schemas.sales import SalesOrderCreate
    from app.schemas.salesman import SalesmanCreate
    from app.services.customer_service import create_customer
    from app.services.sales_order_service import create_order
    from app.services.salesman_service import create_salesman

    customers = []
    for i, (name, province, credit) in enumerate(CUSTOMERS, 1):
        address = f"ที่อยู่สมมติสำหรับทดสอบ จ.{province}"
        record = create_customer(
            db,
            CustomerCreate(
                code=f"DEMO-CUS{i:03}",
                name=f"[ทดสอบ] {name}",
                province=province,
                billing_address=address,
                shipping_address=address,
                credit_days=credit,
                notes="ข้อมูลสมมติ ไม่ใช่ลูกค้าจริง",
            ),
        )
        customers.append(record.id)

    salesmen = []
    for i, (name, region, rate) in enumerate(SALESMEN, 1):
        record = create_salesman(
            db,
            SalesmanCreate(
                code=f"DEMO-SM{i:03}",
                name=f"[ทดสอบ] {name}",
                region=region,
                commission_rate=rate,
                notes="ข้อมูลพนักงานขายสมมติ",
            ),
        )
        salesmen.append(record.id)

    units = {}
    for code, th, en in (
        ("PCS", "ชิ้น", "Piece"),
        ("DOZEN", "โหล", "Dozen"),
        ("BOX", "กล่อง", "Box"),
        ("BUNDLE", "มัด", "Bundle"),
    ):
        unit = db.scalar(select(Unit).where(Unit.code == code))
        if unit is None:
            unit = Unit(code=code, name_th=th, name_en=en)
            db.add(unit)
            db.flush()
        if not unit.is_active or unit.name_th != th:
            raise RuntimeError(
                f"Reference unit {code} is inactive or has an unexpected name."
            )
        units[code] = unit.id

    packages = []
    for i, product in enumerate(PRODUCTS, 1):
        item = CatalogItem(
            code=f"DEMO-P{i:03}", name=f"[ทดสอบ] {product.name}", item_type="product"
        )
        db.add(item)
        db.flush()
        mapping = {}
        parent = None
        base = 1
        for code, quantity, price in (
            ("PCS", 1, product.piece),
            ("DOZEN", 12, product.dozen),
            ("BOX", product.dozens_per_box, product.box),
            (
                "BUNDLE",
                product.boxes_per_bundle,
                product.box * product.boxes_per_bundle - 50,
            ),
        ):
            base *= quantity
            package = CatalogItemUnit(
                catalog_item_id=item.id,
                unit_id=units[code],
                packaging_code=code,
                parent_item_unit_id=parent,
                quantity_per_parent=quantity,
                base_quantity=base,
                selling_price=price,
                is_sellable=True,
            )
            db.add(package)
            db.flush()
            parent = package.id
            mapping[code] = (item.id, package.id)
        packages.append(mapping)

    for i, (name, price) in enumerate(SERVICES, 1):
        item = CatalogItem(
            code=f"DEMO-SVC{i:03}", name=f"[ทดสอบ] {name}", item_type="service"
        )
        db.add(item)
        db.flush()
        package = CatalogItemUnit(
            catalog_item_id=item.id,
            unit_id=units["PCS"],
            packaging_code="PCS",
            quantity_per_parent=1,
            base_quantity=1,
            selling_price=price,
            is_sellable=True,
        )
        db.add(package)
        db.flush()
        packages.append({"PCS": (item.id, package.id)})

    for spec in order_specs():
        items = []
        for product, code, quantity in spec["lines"]:
            item_id, unit_id = packages[product][code]
            items.append(
                {
                    "catalog_item_id": item_id,
                    "catalog_item_unit_id": unit_id,
                    "quantity": quantity,
                }
            )
        owner = spec["owner"]
        order = create_order(
            db,
            SalesOrderCreate(
                customer_id=customers[spec["customer"]],
                salesman_id=None if owner is None else salesmen[owner],
                order_date=spec["order_date"],
                discount_type=spec["discount_type"],
                discount_value=spec["discount_value"],
                vat_enabled=spec["vat_enabled"],
                vat_rate=spec["vat_rate"],
                items=items,
                notes="DEMO — ข้อมูลสำหรับทดสอบเท่านั้น",
            ),
        )
        if order.status != "draft":
            raise RuntimeError("Unexpected order status: seed must create drafts only.")
    db.flush()


def verify_seed(db):
    expected = {table: 0 for table in RESET_TABLES}
    expected.update(
        customers=12,
        salesmen=4,
        catalog_items=13,
        catalog_item_units=43,
        sales_orders=30,
        sales_order_items=sum(len(s["lines"]) for s in order_specs()),
    )
    for table, count in expected.items():
        actual = db.execute(text(f'SELECT count(*) FROM "{table}"')).scalar_one()
        if actual != count:
            raise RuntimeError(f"Unexpected {table}: {actual}, expected {count}")
    direct = db.execute(
        text("SELECT count(*) FROM sales_orders WHERE salesman_id IS NULL")
    ).scalar_one()
    drafts = db.execute(
        text("SELECT count(*) FROM sales_orders WHERE status='draft'")
    ).scalar_one()
    if direct != 8 or drafts != 30:
        raise RuntimeError("Incorrect order distribution or status.")


def reset_and_seed(conn):
    # PostgreSQL transactional TRUNCATE, RESTRICT (no cascade).
    # Unknown references fail rather than silently wiping another table.
    with conn.begin():
        check_schema(conn)
        ensure_offline(conn)
        conn.exec_driver_sql("SET LOCAL lock_timeout = '5s'")
        targets = ", ".join(f'public."{table}"' for table in RESET_TABLES)
        conn.exec_driver_sql(f"TRUNCATE TABLE {targets} RESTART IDENTITY RESTRICT")
        with Session(bind=conn, join_transaction_mode="create_savepoint") as db:
            seed_records(db)
            verify_seed(db)
            db.commit()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Enable reset after backup and confirmation",
    )
    parser.add_argument(
        "--backup-dir", type=Path, default=Path.home() / "PTBiz-demo-backups"
    )
    args = parser.parse_args()
    from app.db.session import engine

    guard_url(engine.url)
    with engine.connect() as conn:
        check_schema(conn)
        if (
            conn.execute(text("SELECT current_database()")).scalar_one()
            != engine.url.database
        ):
            raise RuntimeError("Configured and connected database names differ.")
        print(
            f"Target: {engine.url.host}:{engine.url.port or 5432}/{engine.url.database}"
        )
        for table in RESET_TABLES:
            print(f"{table}: {count_rows(conn, table)}")
        conn.rollback()
        if not args.apply:
            print("Dry run only: no database changes. Use --apply to continue.")
            return
        ensure_offline(conn)
        phrase = f"RESET LOCAL {engine.url.database}"
        if (
            input(f"ALL listed records will be deleted. Type {phrase} to proceed: ")
            != phrase
        ):
            raise SystemExit("Cancelled; no records changed.")
        backup = backup_database(conn, engine.url, args.backup_dir)
        print(f"Verified backup archive: {backup}")
        conn.rollback()
        reset_and_seed(conn)
        print(
            "Demo reset committed: 12 customers, 4 salesmen, 13 catalogue items, "
            "30 drafts, zero invoices."
        )


if __name__ == "__main__":
    main()
