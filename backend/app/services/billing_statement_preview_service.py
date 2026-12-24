"""Read-only candidate lookup and transaction-safe billing preview service."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.company_identity import get_company_snapshot
from app.core.exceptions import ConflictError, NotFoundError
from app.models.billing_statement import BillingStatementReservation
from app.models.customer import Customer
from app.models.sales import Invoice
from app.schemas.billing_statement import (
    BillingStatementPeriod,
    BillingStatementPreview,
    BillingStatementPreviewRequest,
)
from app.schemas.payment import ReceivableRead
from app.services.billing_statement_calculation import build_billing_preview
from app.services.receivable_service import (
    get_receivables_by_ids,
    list_receivables,
)

CUSTOMER_FIELDS = (
    "code",
    "name",
    "contact_name",
    "phone",
    "email",
    "tax_id",
    "branch_code",
    "billing_address",
    "shipping_address",
    "province",
    "postal_code",
)


def list_eligible_invoices(
    db: Session,
    period: BillingStatementPeriod,
    *,
    search: str | None = None,
    skip: int = 0,
    limit: int = 100,
) -> list[ReceivableRead]:
    if db.get(Customer, period.customer_id) is None:
        raise NotFoundError("Customer not found")
    if skip < 0 or not 1 <= limit <= 500:
        raise ValueError("Invalid invoice pagination")
    # The exclusion is inside the SQL query, BEFORE offset/limit so a
    # page never appears empty merely because its invoices are reserved.
    return list_receivables(
        db,
        customer_id=period.customer_id,
        search=search,
        date_from=period.period_start,
        date_to=min(period.period_end, period.billing_date),
        outstanding_only=True,
        exclude_reserved=True,
        skip=skip,
        limit=limit,
    )


def lock_billing_invoices(db: Session, invoice_ids: list[UUID]) -> None:
    """Same deterministic invoice row locks as returns and payments."""
    found = set(
        db.scalars(
            select(Invoice.id)
            .where(Invoice.id.in_(invoice_ids))
            .order_by(Invoice.id)
            .with_for_update()
        ).all()
    )
    if found != set(invoice_ids):
        raise NotFoundError("One or more invoices were not found")


def preview_billing_statement(
    db: Session, data: BillingStatementPreviewRequest
) -> BillingStatementPreview:
    """Leave the transaction open for the caller to issue or save a draft.

    Lock customer first, then invoice IDs in order, matching payment service.
    Under PostgreSQL READ COMMITTED, subsequent reads see committed payments
    and returns after acquiring the locks. This service never commits.
    """
    customer = db.scalar(
        select(Customer)
        .where(Customer.id == data.customer_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if customer is None:
        raise NotFoundError("Customer not found")

    lock_billing_invoices(db, data.invoice_ids)
    positions = get_receivables_by_ids(db, data.invoice_ids)
    reserved = set(
        db.scalars(
            select(BillingStatementReservation.invoice_id).where(
                BillingStatementReservation.invoice_id.in_(data.invoice_ids)
            )
        ).all()
    )
    company = get_company_snapshot()
    snapshot = {key: getattr(customer, key, None) for key in CUSTOMER_FIELDS}
    try:
        return build_billing_preview(
            data,
            positions=positions,
            reserved_invoice_ids=reserved,
            customer_snapshot=snapshot,
            company_snapshot=company,
        )
    except ValueError as exc:
        raise ConflictError(str(exc)) from exc
