"""Exercise the installed services against the guarded Phase 9.13 QA database."""

from decimal import Decimal

from app.services.business_report_service import get_business_report
from app.services.dashboard_service import get_dashboard_summary
from scripts.demo_full_data import bangkok_today
from scripts.demo_full_seed import seed_records
from tests.test_phase913_postgres_workflow import pytestmark, qa

__all__ = ["pytestmark", "qa"]


def test_full_demo_reports_match_dashboard(qa, monkeypatch):
    from app.services import payment_service

    monkeypatch.setattr(
        payment_service, "get_company_snapshot", lambda: {"name": "PTBiz QA"}
    )
    db, migrate = qa
    migrate()
    today = bangkok_today()
    seed_records(db, today)
    start = today.replace(day=1)
    dashboard = get_dashboard_summary(db, date_from=start, date_to=today)

    def report(kind, group="date"):
        return get_business_report(
            db, kind=kind, group=group, date_from=start, date_to=today
        )

    for group in ("date", "customer", "salesman"):
        result = report("sales", group)
        assert Decimal(result.totals["net_sales"]) == dashboard.totals.net_sales
        assert Decimal(result.totals["returns"]) == dashboard.totals.returns

    products = report("sales", "product")
    assert sum(Decimal(row["net_sales"]) for row in products.rows) > 0
    receipts = report("payments")
    assert Decimal(receipts.totals["received"]) == dashboard.payments_received
    returns = report("returns")
    assert Decimal(returns.totals["ex_vat"]) == dashboard.totals.returns
    ageing = report("receivables")
    assert Decimal(ageing.totals["outstanding"]) == dashboard.outstanding
    assert (
        sum(Decimal(ageing.totals[k]) for k in ("age_30", "age_60", "age_90", "age_91"))
        == dashboard.overdue
    )
    assert (
        Decimal(ageing.totals["current"]) + dashboard.overdue == dashboard.outstanding
    )
