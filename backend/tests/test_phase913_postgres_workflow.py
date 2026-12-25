"""Opt-in service workflow using a disposable PostgreSQL database and schema.

Never uses the application's configured database URL. The database name must
start with ptbiz_qa_ and the host must be loopback. Only this test's new schema
is dropped. No HTTP server nor actual company config is required.
"""

from datetime import date, datetime, timedelta
from decimal import Decimal
from importlib.util import module_from_spec, spec_from_file_location
from os import getenv
from pathlib import Path
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

URL = getenv("PTBIZ_QA_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="Set disposable PTBIZ_QA_DATABASE_URL")
D = Decimal
DAY = date(2025, 1, 10)


@pytest.fixture
def qa(monkeypatch):
    # Delay application imports until opt-in, and ignore the real settings URL.
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    import app.models  # noqa: F401
    from app.db.base import Base
    from app.models.commission_ledger import commission_baselines, commission_entries
    from app.services import billing_statement_preview_service, invoice_service

    url = make_url(URL)
    if (
        url.get_backend_name() != "postgresql"
        or url.host not in ("localhost", "127.0.0.1", "::1")
        or not url.database
        or not url.database.startswith("ptbiz_qa_")
    ):
        pytest.fail("Refusing non-disposable/non-loopback QA database")
    engine = sa.create_engine(url)
    schema = "qa_" + uuid4().hex
    company = {"name": "PTBiz QA", "name_th": "บริษัททดสอบ"}
    monkeypatch.setattr(invoice_service, "get_company_snapshot", lambda: company)
    monkeypatch.setattr(
        billing_statement_preview_service, "get_company_snapshot", lambda: company
    )
    created = False
    try:
        with engine.connect() as conn:
            conn.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
            conn.commit()
            created = True
            conn.exec_driver_sql(f'SET search_path TO "{schema}"')
            conn.commit()
            skip_tables = {commission_entries.name, commission_baselines.name}
            tables = [
                t for t in Base.metadata.sorted_tables if t.name not in skip_tables
            ]
            Base.metadata.create_all(conn, tables=tables, checkfirst=False)
            conn.commit()

            def migrate():
                path = (
                    Path(__file__).resolve().parents[1]
                    / "alembic/versions/d912c0a55101_commission_ledger.py"
                )
                spec = spec_from_file_location("qa_commission_migration", path)
                module = module_from_spec(spec)
                spec.loader.exec_module(module)
                with conn.begin(), Operations.context(MigrationContext.configure(conn)):
                    module.upgrade()

            with Session(conn) as db:
                yield db, migrate
            conn.rollback()
    finally:
        if created:
            with engine.begin() as cleanup:
                cleanup.exec_driver_sql(f'DROP SCHEMA "{schema}" CASCADE')
        engine.dispose()


def make_invoice(db, customer=None, salesman=None):
    from app.models.customer import Customer
    from app.schemas.sales import InvoiceIssue, SalesOrderCreate
    from app.services import invoice_service, sales_order_service

    if customer is None:
        customer = Customer(
            code="QA-" + uuid4().hex[:10], name="QA Customer", credit_days=30
        )
        db.add(customer)
        db.commit()
    order = sales_order_service.create_order(
        db,
        SalesOrderCreate(
            customer_id=customer.id,
            salesman_id=salesman.id if salesman else None,
            order_date=DAY,
            discount_type="percentage",
            discount_value="10",
            vat_enabled=True,
            vat_rate="7",
            items=[
                {
                    "item_name": "QA plastic",
                    "unit_name": "ชิ้น",
                    "quantity": 10,
                    "unit_price": "1000",
                }
            ],
        ),
    )
    payload = InvoiceIssue(invoice_date=DAY)
    issued = invoice_service.issue_invoice(db, order.id, payload)
    assert invoice_service.issue_invoice(db, order.id, payload).id == issued.id
    assert issued.total_amount == D("9630")
    return issued


def make_salesman(db):
    from app.models.salesman import Salesman

    s = Salesman(
        code="QA-" + uuid4().hex[:10], name="QA Salesman", commission_rate=D("3")
    )
    db.add(s)
    db.commit()
    return s


def pay(db, invoice, amount):
    from app.schemas.payment import PaymentCreate, PaymentPreviewRequest
    from app.services import payment_service as svc

    data = PaymentPreviewRequest(
        customer_id=invoice.customer_id,
        payment_date=DAY,
        payment_method="cash",
        total_amount=amount,
        allocations=[{"invoice_id": invoice.id, "amount": amount}],
    )
    preview = svc.preview_payment(db, data)
    request = PaymentCreate(
        **data.model_dump(), request_id=uuid4(), preview_token=preview.preview_token
    )
    payment = svc.create_payment(db, request)
    assert svc.create_payment(db, request).id == payment.id
    return payment


def return_items(db, invoice, quantity):
    from app.schemas.sales_return import ReturnPreviewRequest, SalesReturnCreate
    from app.services import sales_return_service as svc

    data = ReturnPreviewRequest(
        invoice_id=invoice.id,
        return_date=DAY,
        reason="QA example",
        items=[{"invoice_item_id": invoice.items[0].id, "quantity": quantity}],
    )
    preview = svc.preview_return(db, data)
    request = SalesReturnCreate(
        **data.model_dump(), request_id=uuid4(), preview_token=preview.preview_token
    )
    record = svc.create_return(db, request)
    assert svc.create_return(db, request).id == record.id
    return record


def request_batch(db, invoice_ids=None):
    from app.schemas.billing_batch import BatchConfirm, BatchFilters
    from app.services.billing_batch_service import preview_batch

    filters = BatchFilters(
        scope="company",
        period_start=DAY,
        period_end=DAY,
        billing_date=DAY,
        selected_invoice_ids=invoice_ids,
    )
    preview = preview_batch(db, filters)
    return BatchConfirm(
        filters=filters, preview_token=preview.preview_token, request_id=uuid4()
    )


def ledger(db, invoice_id):
    from app.models.commission_ledger import commission_entries as e

    return db.execute(
        sa.select(
            sa.func.count(), sa.func.coalesce(sa.func.sum(e.c.commission_delta), 0)
        ).where(e.c.invoice_id == invoice_id)
    ).one()


def test_full_workflow(qa):
    from app.core.exceptions import ConflictError
    from app.schemas.payment import PaymentCancel
    from app.schemas.sales_return import SalesReturnCancel
    from app.services import billing_batch_confirmation as batches
    from app.services import payment_service, sales_return_service
    from app.services.batch_collection_pdf import prepare_collection_package
    from app.services.commission_service import get_commission_report
    from app.services.receivable_service import get_receivable

    db, migrate = qa
    migrate()
    salesperson = make_salesman(db)
    invoice = make_invoice(db, salesman=salesperson)
    assert ledger(db, invoice.id) == (1, D("270"))
    payment = pay(db, invoice, D("4000"))
    assert get_receivable(db, invoice.id).outstanding_amount == D("5630")
    first = batches.confirm_batch(db, request_batch(db, [invoice.id]))
    assert first.total_amount == D("5630")
    salesperson.commission_rate = D("5")
    db.commit()
    stale = request_batch(db, [invoice.id])
    ret = return_items(db, invoice, 2)
    assert ret.total_amount == D("1926")
    assert get_receivable(db, invoice.id).outstanding_amount == D("3704")
    assert ledger(db, invoice.id) == (2, D("216"))
    with pytest.raises(ConflictError):
        batches.confirm_batch(db, stale)
    second_request = request_batch(db, [invoice.id])
    second = batches.confirm_batch(db, second_request)
    assert second.total_amount == D("3704")
    assert batches.confirm_batch(db, second_request).id == second.id
    detail = batches.get_batch(db, second.batches[0].id)
    assert all(item.kind == "carry_forward" for item in detail.items)
    docs = prepare_collection_package(db, detail)
    assert [landscape for _, landscape in docs] == [True, False]
    assert invoice.invoice_number in docs[1][0]
    assert ledger(db, invoice.id) == (2, D("216"))
    payment_service.cancel_payment(db, payment.id, PaymentCancel(reason="QA reversal"))
    assert get_receivable(db, invoice.id).outstanding_amount == D("7704")
    sales_return_service.cancel_return(
        db, ret.id, SalesReturnCancel(reason="QA reversal")
    )
    assert get_receivable(db, invoice.id).outstanding_amount == D("9630")
    assert ledger(db, invoice.id) == (3, D("270"))

    fully_paid = make_invoice(db, salesman=salesperson)
    pay(db, fully_paid, D("9630"))
    assert get_receivable(db, fully_paid.id).outstanding_amount == 0
    assert ledger(db, fully_paid.id) == (1, D("450"))
    direct = make_invoice(db)
    assert ledger(db, direct.id) == (0, D("0"))
    all_dates = get_commission_report(
        db, date_from=DAY, date_to=date.today() + timedelta(days=2)
    )
    assert all_dates.totals.commission_amount == D("720")
    assert all_dates.totals.invoice_count == 4
    assert not any(x.invoice_id == direct.id for x in all_dates.lines)
    assert {x.batch_number for x in all_dates.lines if x.invoice_id == invoice.id} == {
        first.batches[0].batch_number
    }
    assert all(
        x.batch_number is None for x in all_dates.lines if x.invoice_id == fully_paid.id
    )


def test_legacy_review_after_migration(qa):
    from app.core.exceptions import ConflictError
    from app.schemas.commission import BaselineReview
    from app.services.commission_ledger_service import list_pending, review_baseline
    from app.services.commission_service import get_commission_report

    db, migrate = qa
    salesperson = make_salesman(db)
    accounted = make_invoice(db, salesman=salesperson)
    unaccounted = make_invoice(db, salesman=salesperson)
    db.commit()
    migrate()
    ret = return_items(db, accounted, 2)
    assert ret.total_amount == D("1926")
    assert ledger(db, accounted.id) == (2, D("216"))
    pending = list_pending(db)
    assert {x.invoice_id for x in pending} == {accounted.id, unaccounted.id}
    end = datetime.now().date() + timedelta(days=2)
    before = get_commission_report(db, date_from=DAY, date_to=end)
    assert before.pending_legacy_count == 2 and before.totals.commission_amount == 0
    review_baseline(
        db,
        accounted.id,
        BaselineReview(decision="already_accounted", confirmation="REVIEWED"),
    )
    review_baseline(
        db, unaccounted.id, BaselineReview(decision="include", confirmation="REVIEWED")
    )
    after = get_commission_report(db, date_from=DAY, date_to=end)
    assert after.pending_legacy_count == 0
    assert after.totals.commission_amount == D("216")  # -54 adjustment +270 opening
    with pytest.raises(ConflictError):
        review_baseline(
            db,
            accounted.id,
            BaselineReview(decision="include", confirmation="REVIEWED"),
        )
