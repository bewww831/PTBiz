"""Read-only analytics. Each document contributes once to each metric."""

from datetime import date, datetime
from decimal import Decimal, localcontext

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.payment import Payment
from app.models.sales import Invoice, InvoiceItem
from app.models.sales_return import SalesReturn, SalesReturnItem
from app.schemas.dashboard import DashboardSummary
from app.schemas.payment import THAILAND_TIME
from app.services.commission_service import get_commission_report
from app.services.dashboard_calculation import (
    ProductMovement,
    SalesMovement,
    aggregate_sales,
    rank_products,
    validate_period,
)
from app.services.receivable_service import _balance, _statement


def _sales(db: Session, start: date, end: date):
    inv = Invoice
    ret = SalesReturn
    for is_return, query in (
        (
            False,
            select(
                inv.invoice_date,
                inv.total_amount - inv.tax_amount,
                inv.salesman_id,
                inv.salesman_snapshot,
            )
            .where(inv.status == "issued", inv.invoice_date.between(start, end))
            .order_by(inv.invoice_date, inv.id),
        ),
        (
            True,
            select(
                ret.return_date,
                ret.total_amount - ret.tax_amount,
                inv.salesman_id,
                inv.salesman_snapshot,
            )
            .join(inv, inv.id == ret.invoice_id)
            .where(
                inv.status == "issued",
                ret.status == "issued",
                ret.return_date.between(start, end),
            )
            .order_by(ret.return_date, ret.id),
        ),
    ):
        for day, amount, salesman_id, snapshot in db.execute(query):
            info = snapshot or {}
            yield SalesMovement(
                day,
                amount,
                is_return,
                salesman_id,
                str(info.get("name") or "Unknown salesman")
                if salesman_id
                else "Direct company",
                info.get("region") if salesman_id else None,
            )


def _products(db: Session, start: date, end: date):
    item, inv, ret, line = InvoiceItem, Invoice, SalesReturn, SalesReturnItem
    columns = (item.catalog_item_id, item.item_code, item.item_name)
    sales = (
        select(*columns, item.line_subtotal - item.allocated_discount)
        .join(inv, inv.id == item.invoice_id)
        .where(
            inv.status == "issued",
            inv.invoice_date.between(start, end),
            item.item_type == "product",
            item.catalog_item_id.is_not(None),
        )
        .order_by(inv.invoice_date, inv.id, item.id)
    )
    credits = (
        select(*columns, -(line.line_subtotal - line.allocated_discount))
        .select_from(line)
        .join(ret, ret.id == line.sales_return_id)
        .join(item, item.id == line.invoice_item_id)
        .join(inv, inv.id == item.invoice_id)
        .where(
            inv.status == "issued",
            ret.status == "issued",
            ret.invoice_id == inv.id,
            ret.return_date.between(start, end),
            item.item_type == "product",
            item.catalog_item_id.is_not(None),
        )
        .order_by(ret.return_date, inv.id, item.id, line.id)
    )
    for query in (sales, credits):
        for product_id, code, name, amount in db.execute(query):
            yield ProductMovement(product_id, code, name, amount)


def get_dashboard_summary(
    db: Session, *, date_from: date, date_to: date
) -> DashboardSummary:
    validate_period(date_from, date_to)
    now = datetime.now(THAILAND_TIME)
    today = now.date()
    with localcontext() as ctx:
        ctx.prec = 60
        totals, trend, salesmen, granularity = aggregate_sales(
            date_from, date_to, _sales(db, date_from, date_to)
        )
        products = rank_products(_products(db, date_from, date_to))
        payment_count, payments = db.execute(
            select(
                func.count(Payment.id), func.coalesce(func.sum(Payment.total_amount), 0)
            ).where(
                Payment.status == "issued",
                Payment.payment_date.between(date_from, date_to),
            )
        ).one()

        statement, _, _, _ = _statement()
        outstanding = overdue = Decimal("0.00")
        outstanding_count = overdue_count = 0
        for row in db.execute(statement.where(Invoice.status == "issued")):
            balance = _balance(row, today)
            if balance.outstanding_amount > 0:
                outstanding += balance.outstanding_amount
                outstanding_count += 1
                if balance.is_overdue:
                    overdue += balance.outstanding_amount
                    overdue_count += 1

        commissions = get_commission_report(
            db, date_from=date_from, date_to=date_to, skip=0, limit=1
        )
        return DashboardSummary(
            date_from=date_from,
            date_to=date_to,
            calculated_at=now,
            balance_as_of=today,
            trend_granularity=granularity,
            totals=totals,
            payments_received=payments,
            payment_count=payment_count,
            outstanding=outstanding,
            overdue=overdue,
            outstanding_invoice_count=outstanding_count,
            overdue_invoice_count=overdue_count,
            commission=commissions.totals.commission_amount,
            pending_legacy_count=commissions.pending_legacy_count,
            trend=trend,
            salesmen=salesmen,
            top_products=products,
        )
