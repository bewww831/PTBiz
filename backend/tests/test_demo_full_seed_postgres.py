"""Full fixture test in a disposable PostgreSQL schema; no live DB reset."""

from sqlalchemy import text

from scripts.demo_full_data import bangkok_today
from scripts.demo_full_seed import seed_records, verify_seed
from tests.test_phase913_postgres_workflow import pytestmark, qa

__all__ = ["pytestmark", "qa"]


def test_full_seed(qa, monkeypatch):
    from app.services import payment_service

    monkeypatch.setattr(
        payment_service,
        "get_company_snapshot",
        lambda: {"name": "PTBiz QA", "name_th": "บริษัททดสอบ"},
    )
    db, migrate = qa
    migrate()
    as_of = bangkok_today()
    seed_records(db, as_of)
    verify_seed(db, as_of)
    assert db.execute(text("SELECT count(*) FROM billing_batches")).scalar_one() >= 5
    assert db.execute(text("SELECT count(*) FROM billing_statements")).scalar_one() > 0
