"""Build a stable review snapshot without reserving invoices or issuing bills."""

import hashlib
import json
from collections.abc import Iterable
from datetime import datetime
from decimal import localcontext

from app.schemas.billing_batch import (
    BatchCustomer,
    BatchFilters,
    BatchGroup,
    BatchLine,
    BatchPreview,
    BatchTotals,
)
from app.services.receivable_calculation import calculate_receivable


def _add(target: BatchTotals, line: BatchLine) -> None:
    target.invoice_count += 1
    target.total_amount += line.outstanding_amount
    if line.kind == "new":
        target.new_count += 1
        target.new_amount += line.outstanding_amount
    else:
        target.carry_forward_count += 1
        target.carry_forward_amount += line.outstanding_amount


def build_batch_preview(
    filters: BatchFilters, rows: Iterable, calculated_at: datetime
) -> BatchPreview:
    result = BatchPreview(filters=filters, calculated_at=calculated_at)
    groups = {}
    customers = {}
    selected = filters.selected_invoice_ids
    wanted = set(selected) if selected is not None else None
    seen = set()
    included = set()
    cutoff = min(filters.period_end, filters.billing_date)
    with localcontext() as ctx:
        ctx.prec = 60
        for invoice, returned, paid, wrong, claim, statement in rows:
            owner = invoice.salesman_id
            if filters.scope == "salesman" and owner != filters.salesman_id:
                continue
            if filters.scope == "direct" and owner is not None:
                continue
            if filters.scope == "all_salesmen" and owner is None:
                continue
            if invoice.status != "issued" or invoice.invoice_date > cutoff:
                continue
            if (
                not filters.include_older
                and invoice.invoice_date < filters.period_start
            ):
                continue
            if wanted is not None and invoice.id not in wanted:
                continue
            if invoice.id in seen:
                raise ValueError("Duplicate invoice in billing candidate data")
            seen.add(invoice.id)
            if wrong:
                raise ValueError("Payment belongs to a different customer")
            balance = calculate_receivable(
                original_total_amount=invoice.total_amount,
                total_returned_amount=returned,
                total_paid_amount=paid,
                invoice_status=invoice.status,
                due_date=invoice.due_date,
                as_of=filters.billing_date,
            )
            if not balance.outstanding_amount:
                continue
            if claim is not None:
                if (
                    statement is None
                    or statement.id != claim
                    or statement.status != "issued"
                    or statement.customer_id != invoice.customer_id
                    or not statement.billing_statement_number
                ):
                    raise ValueError("Invalid active billing statement reservation")
                if statement.billing_date > filters.billing_date:
                    continue
            elif statement is not None:
                raise ValueError("Unexpected statement without a reservation")

            customer = invoice.customer_snapshot or {}
            salesman = invoice.salesman_snapshot or {}
            if not customer.get("name") or (owner and not salesman.get("name")):
                raise ValueError("Missing invoice customer or salesman snapshot")
            if owner not in groups:
                groups[owner] = BatchGroup(
                    salesman_id=owner,
                    salesman_name=salesman.get("name") if owner else None,
                    salesman_code=salesman.get("code") if owner else None,
                    region=salesman.get("region") if owner else None,
                )
            group = groups[owner]
            key = (owner, invoice.customer_id)
            if key not in customers:
                customers[key] = BatchCustomer(
                    customer_id=invoice.customer_id,
                    customer_name=customer["name"],
                    customer_code=customer.get("code"),
                )
                group.customers.append(customers[key])
                group.customer_count += 1
            entry = customers[key]
            line = BatchLine(
                invoice_id=invoice.id,
                invoice_number=invoice.invoice_number,
                invoice_date=invoice.invoice_date,
                due_date=invoice.due_date,
                original_amount=balance.original_total_amount,
                returned_amount=balance.total_returned_amount,
                paid_amount=balance.total_paid_amount,
                outstanding_amount=balance.outstanding_amount,
                kind="carry_forward" if claim else "new",
                billing_statement_id=claim,
                billing_statement_number=(
                    statement.billing_statement_number if statement else None
                ),
            )
            entry.invoices.append(line)
            included.add(invoice.id)
            for target in (entry, group, result):
                _add(target, line)
    if wanted is not None and wanted != included:
        raise ValueError("Selected invoices changed or are ineligible. Review again.")
    result.customer_count = len({key[1] for key in customers})
    result.groups = sorted(
        groups.values(),
        key=lambda g: (
            g.salesman_id is None,
            g.salesman_name or "",
            str(g.salesman_id),
        ),
    )
    for group in result.groups:
        group.customers.sort(key=lambda c: (c.customer_name, str(c.customer_id)))
    data = result.model_dump(mode="json", exclude={"calculated_at", "preview_token"})
    if selected is not None:
        data["filters"]["selected_invoice_ids"].sort()
    payload = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    result.preview_token = hashlib.sha256(payload).hexdigest()
    return result
