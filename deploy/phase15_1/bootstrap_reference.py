"""Fresh live database reference data only. No reset, no demo data."""

import os

from app.db.session import engine
from app.models.unit import Unit
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

UNITS = (
    ("PCS", "ชิ้น", "Piece"),
    ("DOZEN", "โหล", "Dozen"),
    ("BOX", "กล่อง", "Box"),
    ("BUNDLE", "มัด", "Bundle"),
)
EMPTY_TABLES = (
    "customers",
    "salesmen",
    "catalog_items",
    "catalog_item_units",
    "sales_orders",
    "invoices",
    "sales_returns",
    "payments",
    "billing_statements",
    "billing_runs",
    "billing_batches",
    "commission_entries",
    "auth_users",
)
HEAD = "e142a0c57003"


def main():
    url = engine.url
    if (
        os.getenv("ENVIRONMENT") != "production"
        or url.get_backend_name() != "postgresql"
        or url.host != "postgres"
        or url.database != "ptbiz_live"
        or url.username != "ptbiz_live"
    ):
        raise RuntimeError("Refusing non-live bootstrap target.")
    with Session(engine) as db, db.begin():
        if (
            db.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
            != HEAD
        ):
            raise RuntimeError("Unexpected migration revision.")
        for table in EMPTY_TABLES:
            # Table names are a constant allowlist, not user input.
            count = db.execute(text(f'SELECT count(*) FROM "{table}"')).scalar_one()
            if count:
                raise RuntimeError(f"Expected empty table: {table}. Nothing changed.")
        for code, th, en in UNITS:
            unit = db.scalar(select(Unit).where(Unit.code == code))
            if unit is None:
                db.add(Unit(code=code, name_th=th, name_en=en))
            elif not unit.is_active or unit.name_th != th or unit.name_en != en:
                raise RuntimeError(f"Unexpected existing unit: {code}")
        db.flush()
        count = db.scalar(select(func.count()).select_from(Unit))
        print(f"Reference units available: {count}. No business data inserted.")


if __name__ == "__main__":
    main()
