"""Pure billing payment membership and reservation checks."""

from collections.abc import Collection
from uuid import UUID

from app.schemas.payment import PaymentPreviewRequest


def validate_reservations(
    invoice_ids: Collection[UUID], reserved_ids: Collection[UUID]
) -> None:
    if not invoice_ids or set(invoice_ids) != set(reserved_ids):
        raise ValueError("Issued billing statement reservations do not match its items")


def validate_statement_payment_scope(
    *,
    status: str,
    customer_id: UUID,
    invoice_ids: Collection[UUID],
    data: PaymentPreviewRequest,
) -> None:
    if status != "issued":
        raise ValueError("Only issued billing statements may record payments")
    if data.customer_id != customer_id:
        raise ValueError("Payment customer does not match billing statement")
    requested = {allocation.invoice_id for allocation in data.allocations}
    if not requested or not requested.issubset(set(invoice_ids)):
        raise ValueError("Only invoices on this billing statement may be allocated")
