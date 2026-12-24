from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest import TestCase
from uuid import uuid4

from app.schemas.billing_batch import BatchFilters
from app.services.billing_batch_preview import build_batch_preview

D = Decimal
DAY = date(2026, 12, 31)
START = date(2026, 12, 1)
NOW = datetime(2026, 12, 31, tzinfo=UTC)
OWNER, OTHER, CUSTOMER = uuid4(), uuid4(), uuid4()


def row(owner=OWNER, *, paid="100", billed=False, day=DAY, customer=CUSTOMER):
    inv = SimpleNamespace(
        id=uuid4(),
        invoice_number="INV-1",
        invoice_date=day,
        due_date=DAY,
        status="issued",
        total_amount=D("1070.00"),
        customer_id=customer,
        customer_snapshot={"name": "ร้านทดสอบ", "code": "C1"},
        salesman_id=owner,
        salesman_snapshot={"name": "Sales", "region": "South"} if owner else None,
    )
    bill = (
        SimpleNamespace(
            id=uuid4(),
            customer_id=customer,
            billing_statement_number="BS-1",
            billing_date=day,
            status="issued",
        )
        if billed
        else None
    )
    return inv, D("70.00"), D(paid), 0, bill.id if bill else None, bill


def preview(rows, **changes):
    fields = dict(scope="company", period_start=START, period_end=DAY, billing_date=DAY)
    fields.update(changes)
    return build_batch_preview(BatchFilters(**fields), rows, NOW)


class BillingBatchPreviewTests(TestCase):
    def test_split_same_customer_by_invoice_owner(self):
        rows = [row(), row(), row(OTHER), row(None)]
        result = preview(rows)
        self.assertEqual(result.customer_count, 1)
        self.assertEqual(len(result.groups), 3)
        self.assertEqual(result.total_amount, D("3600.00"))
        own = preview(rows, scope="salesman", salesman_id=OWNER)
        self.assertEqual(own.invoice_count, 2)
        self.assertEqual(own.groups[0].customer_count, 1)
        self.assertEqual(preview(rows, scope="direct").invoice_count, 1)
        self.assertEqual(preview(rows, scope="all_salesmen").invoice_count, 3)

    def test_older_bill_and_unbilled_are_distinct(self):
        old = START - timedelta(days=7)
        rows = [row(day=old), row(billed=True, day=old, paid="500")]
        self.assertEqual(preview(rows).invoice_count, 0)
        result = preview(rows, include_older=True)
        self.assertEqual(result.new_amount, D("900"))
        self.assertEqual(result.carry_forward_amount, D("500"))
        self.assertEqual(result.total_amount, D("1400"))
        line = result.groups[0].customers[0].invoices[1]
        self.assertEqual(line.billing_statement_id, rows[1][4])

    def test_paid_cancelled_and_future_excluded(self):
        cancelled = row()
        cancelled[0].status = "cancelled"
        rows = [row(paid="1000"), cancelled, row(day=DAY + timedelta(days=1))]
        self.assertEqual(preview(rows).groups, [])
        self.assertEqual(preview([row()], billing_date=START).invoice_count, 0)

    def test_review_selection_and_stale_ids(self):
        rows = [row(), row(paid="230")]
        result = preview(rows, selected_invoice_ids=[rows[1][0].id])
        self.assertEqual(result.total_amount, D("770"))
        self.assertEqual(preview(rows, selected_invoice_ids=[]).total_amount, 0)
        with self.assertRaises(ValueError):
            preview(rows, selected_invoice_ids=[uuid4()])

    def test_no_duplicate_invoices(self):
        item = row()
        with self.assertRaises(ValueError):
            preview([item, item])
        with self.assertRaises(ValueError):
            preview([item], selected_invoice_ids=[item[0].id] * 2)

    def test_token_tracks_balance_changes(self):
        item = row()
        result = preview([item])
        later = build_batch_preview(result.filters, [item], NOW + timedelta(days=1))
        self.assertEqual(result.preview_token, later.preview_token)
        changed = (*item[:2], D("200"), *item[3:])
        self.assertNotEqual(result.preview_token, preview([changed]).preview_token)

    def test_unrelated_or_cancelled_reservation(self):
        item = row(billed=True)
        item[-1].customer_id = uuid4()
        with self.assertRaises(ValueError):
            preview([item])
        item = row(billed=True)
        item[-1].status = "cancelled"
        with self.assertRaises(ValueError):
            preview([item])

    def test_invalid_input(self):
        for fields in (
            {"scope": "salesman"},
            {"scope": "direct", "salesman_id": OWNER},
            {"period_end": START - timedelta(days=1)},
            {"scope": "unknown"},
        ):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                preview([], **fields)
