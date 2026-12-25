"""Read-only management reporting based on issued documents and current balances."""

from datetime import date, datetime
from decimal import Decimal, localcontext

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.payment import Payment
from app.models.sales import Invoice, InvoiceItem
from app.models.sales_return import SalesReturn, SalesReturnItem
from app.schemas.business_report import (
    BusinessReport,
    ReportColumn,
    ReportKind,
    SalesGroup,
)
from app.schemas.payment import THAILAND_TIME
from app.services.business_report_calculation import (
    age_bucket,
    amount,
    group_movements,
    select_rows,
    summarize,
)
from app.services.dashboard_calculation import validate_period
from app.services.receivable_service import _balance, _statement

ZERO = Decimal(0)


def col(key, label, kind="text", total=False):
    return ReportColumn(key=key, label=label, kind=kind, total=total)


def _identity(snapshot):
    snap = snapshot or {}
    return (
        " · ".join(str(v) for v in (snap.get("code"), snap.get("name")) if v)
        or "Unknown"
    )


def _sales_movements(db, start, end, group):
    i, r = Invoice, SalesReturn
    if group == "product":
        p, return_item = InvoiceItem, SalesReturnItem
        columns = (p.catalog_item_id, p.item_code, p.item_name)
        sale = (
            select(*columns, p.line_subtotal - p.allocated_discount)
            .join(i, i.id == p.invoice_id)
            .where(
                i.status == "issued",
                i.invoice_date.between(start, end),
                p.item_type == "product",
                p.catalog_item_id.is_not(None),
            )
            .order_by(i.invoice_date, i.id, p.id)
        )
        credit = (
            select(*columns, return_item.line_subtotal - return_item.allocated_discount)
            .select_from(return_item)
            .join(r, r.id == return_item.sales_return_id)
            .join(p, p.id == return_item.invoice_item_id)
            .join(i, i.id == p.invoice_id)
            .where(
                r.status == "issued",
                i.status == "issued",
                r.invoice_id == i.id,
                r.return_date.between(start, end),
                p.item_type == "product",
                p.catalog_item_id.is_not(None),
            )
            .order_by(r.return_date, r.id, return_item.id)
        )
        for is_return, query in ((False, sale), (True, credit)):
            for key, code, name, value in db.execute(
                query.execution_options(yield_per=500)
            ):
                label = " · ".join(str(x) for x in (code, name) if x)
                yield (
                    key,
                    label,
                    ZERO if is_return else value,
                    value if is_return else ZERO,
                )
        return
    columns = (i.customer_id, i.customer_snapshot, i.salesman_id, i.salesman_snapshot)
    sale = (
        select(i.invoice_date, *columns, i.total_amount - i.tax_amount)
        .where(i.status == "issued", i.invoice_date.between(start, end))
        .order_by(i.invoice_date, i.id)
    )
    credit = (
        select(r.return_date, *columns, r.total_amount - r.tax_amount)
        .join(i, i.id == r.invoice_id)
        .where(
            i.status == "issued",
            r.status == "issued",
            r.return_date.between(start, end),
        )
        .order_by(r.return_date, r.id)
    )
    for is_return, query in ((False, sale), (True, credit)):
        for day, cid, customer, sid, salesman, value in db.execute(
            query.execution_options(yield_per=500)
        ):
            if group == "date":
                key, label = day, day.isoformat()
            elif group == "customer":
                key, label = cid, _identity(customer)
            else:
                key, label = sid, _identity(salesman) if sid else "Direct company"
            yield key, label, ZERO if is_return else value, value if is_return else ZERO


def _receivables(db, today):
    query, _, _, _ = _statement()
    for row in db.execute(
        query.where(Invoice.status == "issued")
        .order_by(Invoice.due_date, Invoice.invoice_number, Invoice.id)
        .execution_options(yield_per=500)
    ):
        inv = row[0]
        bal = _balance(row, today)
        if bal.outstanding_amount == 0:
            continue
        bucket = age_bucket(inv.due_date, today)
        yield {
            "invoice": inv.invoice_number,
            "customer": _identity(inv.customer_snapshot),
            "due": inv.due_date.isoformat(),
            "outstanding": amount(bal.outstanding_amount),
            **{
                k: amount(bal.outstanding_amount if k == bucket else ZERO)
                for k in ("current", "age_30", "age_60", "age_90", "age_91")
            },
        }


def _payments(db, start, end):
    query = (
        select(Payment)
        .where(Payment.status == "issued", Payment.payment_date.between(start, end))
        .order_by(Payment.payment_date, Payment.payment_number)
    )
    for p in db.scalars(query.execution_options(yield_per=500)):
        yield {
            "number": p.payment_number,
            "date": p.payment_date.isoformat(),
            "customer": _identity(p.customer_snapshot),
            "method": p.payment_method,
            "reference": p.reference or "",
            "received": amount(p.total_amount),
        }


def _returns(db, start, end):
    r, return_item, p, i = SalesReturn, SalesReturnItem, InvoiceItem, Invoice
    query = (
        select(r, return_item, p, i)
        .select_from(return_item)
        .join(r, r.id == return_item.sales_return_id)
        .join(p, p.id == return_item.invoice_item_id)
        .join(i, i.id == r.invoice_id)
        .where(
            i.status == "issued",
            r.status == "issued",
            p.invoice_id == i.id,
            r.return_date.between(start, end),
        )
        .order_by(r.return_date, r.return_number, return_item.line_number)
    )
    for record, line, item, inv in db.execute(query.execution_options(yield_per=500)):
        yield {
            "number": record.return_number,
            "date": record.return_date.isoformat(),
            "invoice": inv.invoice_number,
            "customer": _identity(inv.customer_snapshot),
            "item": " · ".join(str(x) for x in (item.item_code, item.item_name) if x),
            "unit": item.unit_name,
            "quantity": str(line.quantity),
            "ex_vat": amount(line.line_subtotal - line.allocated_discount),
            "vat": amount(line.allocated_tax),
            "credit": amount(line.line_total),
        }


def get_business_report(
    db: Session,
    *,
    kind: ReportKind,
    group: SalesGroup,
    date_from: date,
    date_to: date,
    search: str = "",
) -> BusinessReport:
    now = datetime.now(THAILAND_TIME)
    today = now.date()
    if kind != "receivables":
        validate_period(date_from, date_to)
    with localcontext() as ctx:
        ctx.prec = 60
        if kind == "sales":
            columns = [
                col("label", group.title()),
                col("sales", "Sales ex VAT", "money", True),
                col("returns", "Returns ex VAT", "money", True),
                col("net_sales", "Net sales ex VAT", "money", True),
            ]
            rows = group_movements(_sales_movements(db, date_from, date_to, group))
            title = f"Sales by {group}"
            note = (
                "Issued invoices and returns by document date; "
                "after discounts, excluding VAT."
            )
            if group == "product":
                note += " Catalog products only; services and manual lines excluded."
        elif kind == "receivables":
            columns = [
                col("invoice", "Invoice"),
                col("customer", "Customer"),
                col("due", "Due date"),
                col("outstanding", "Outstanding", "money", True),
                col("current", "Not overdue", "money", True),
                col("age_30", "1–30 days", "money", True),
                col("age_60", "31–60 days", "money", True),
                col("age_90", "61–90 days", "money", True),
                col("age_91", "91+ days", "money", True),
            ]
            rows = _receivables(db, today)
            title = "Current receivables and ageing"
            note = (
                "All invoice dates; current outstanding including VAT. "
                "Age is days past due."
            )
        elif kind == "payments":
            columns = [
                col("number", "Receipt"),
                col("date", "Date"),
                col("customer", "Customer"),
                col("method", "Method"),
                col("reference", "Reference"),
                col("received", "Received incl VAT", "money", True),
            ]
            rows = _payments(db, date_from, date_to)
            title = "Payments received"
            note = "Issued receipts by payment date, counted once per receipt."
        else:
            columns = [
                col("number", "Return"),
                col("date", "Date"),
                col("invoice", "Invoice"),
                col("customer", "Customer"),
                col("item", "Item"),
                col("unit", "Unit"),
                col("quantity", "Qty", "integer"),
                col("ex_vat", "Ex VAT", "money", True),
                col("vat", "VAT", "money", True),
                col("credit", "Credit incl VAT", "money", True),
            ]
            rows = _returns(db, date_from, date_to)
            title = "Product and service returns"
            note = (
                "Issued return line detail; "
                "quantities are in each original selling unit."
            )
        filtered = select_rows(columns, rows, search)
        return BusinessReport(
            kind=kind,
            title=title,
            group=group,
            date_from=None if kind == "receivables" else date_from,
            date_to=None if kind == "receivables" else date_to,
            calculated_at=now,
            balance_as_of=today if kind == "receivables" else None,
            search=search.strip(),
            note=note,
            columns=columns,
            rows=filtered,
            totals=summarize(columns, filtered),
        )
