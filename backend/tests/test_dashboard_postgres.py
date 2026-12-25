"""Reuses the guarded disposable-database fixture from Phase 9.13."""

from datetime import timedelta
from decimal import Decimal

from app.services.dashboard_service import get_dashboard_summary
from tests.test_phase913_postgres_workflow import (
    DAY,
    make_invoice,
    make_salesman,
    pay,
    pytestmark,
    qa,
    return_items,
)

D = Decimal

# Imported fixture and opt-in marker are used by pytest.
__all__ = ["pytestmark", "qa"]


def test_dashboard_documents_not_billing_totals(qa):
    db, migrate = qa
    migrate()
    salesman = make_salesman(db)
    invoice = make_invoice(db, salesman=salesman)
    make_invoice(db)
    pay(db, invoice, D("4000"))
    return_items(db, invoice, 2)

    result = get_dashboard_summary(db, date_from=DAY, date_to=DAY)
    assert result.totals.sales == D("18000")
    assert result.totals.returns == D("1800")
    assert result.totals.net_sales == D("16200")
    assert result.totals.invoice_count == 2
    assert result.payments_received == D("4000")
    assert result.outstanding == D("13334")
    assert result.commission == D("216")
    assert len(result.salesmen) == 2
    assert result.top_products == []  # fixture uses manual lines

    tomorrow = DAY + timedelta(days=1)
    later = get_dashboard_summary(db, date_from=tomorrow, date_to=tomorrow)
    assert later.totals.net_sales == D("0")
    assert later.payments_received == D("0")
    assert later.outstanding == result.outstanding
