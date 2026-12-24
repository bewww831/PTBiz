from datetime import date
from decimal import Decimal
from unittest import TestCase
from uuid import uuid4

from pydantic import ValidationError

from app.schemas.billing_statement import (
    BillingStatementCancel,
    BillingStatementCreate,
    BillingStatementIssue,
    BillingStatementItemSnapshot,
    BillingStatementPreview,
    BillingStatementPreviewRequest,
    BillingStatementUpdate,
    validate_snapshot_total,
)


def sample(**overrides):
    values = {
        "customer_id": uuid4(),
        "period_start": date(2026, 11, 15),
        "period_end": date(2026, 12, 23),
        "billing_date": date(2026, 12, 23),
        "due_date": date(2027, 1, 15),
        "invoice_ids": [uuid4(), uuid4()],
    }
    values.update(overrides)
    return values


def line(**overrides):
    values = {
        "invoice_id": uuid4(),
        "line_number": 1,
        "invoice_number": "INV-TEST-001",
        "invoice_date": date(2026, 12, 10),
        "due_date": date(2027, 1, 1),
        "original_total_amount": "1000.00",
        "total_returned_amount": "200.00",
        "total_paid_amount": "300.00",
        "outstanding_amount": "500.00",
    }
    values.update(overrides)
    return values


class BillingStatementSchemaTests(TestCase):
    def test_custom_period_and_notes(self):
        data = BillingStatementPreviewRequest(
            **sample(notes="   ", payment_instructions=" เงินโอน ")
        )
        self.assertEqual(data.period_start, date(2026, 11, 15))
        self.assertIsNone(data.notes)
        self.assertEqual(data.payment_instructions, "เงินโอน")

    def test_invalid_dates(self):
        for override in (
            {"period_start": date(2026, 12, 24)},
            {"billing_date": date(2026, 11, 1)},
            {"due_date": date(2026, 12, 22)},
        ):
            with self.subTest(override=override), self.assertRaises(ValidationError):
                BillingStatementPreviewRequest(**sample(**override))

    def test_invoice_selection(self):
        same = uuid4()
        for ids in ([], [same, same], [uuid4() for _ in range(1001)]):
            with self.subTest(count=len(ids)), self.assertRaises(ValidationError):
                BillingStatementPreviewRequest(**sample(invoice_ids=ids))

    def test_client_cannot_supply_financial_values(self):
        for field, value in (
            ("total_amount", "1.00"),
            ("status", "issued"),
            ("customer_snapshot", {}),
            ("outstanding_amount", "1.00"),
        ):
            with self.subTest(field=field), self.assertRaises(ValidationError):
                BillingStatementPreviewRequest(**sample(**{field: value}))

    def test_confirmation_fields(self):
        request = sample()
        token = "a" * 64
        BillingStatementCreate(**request, request_id=uuid4(), preview_token=token)
        BillingStatementUpdate(**request, expected_revision=1, preview_token=token)
        BillingStatementIssue(expected_revision=1, preview_token=token)
        with self.assertRaises(ValidationError):
            BillingStatementCreate(**request, request_id=uuid4())
        for revision in (0, -1, True, "1"):
            with self.subTest(revision=revision), self.assertRaises(ValidationError):
                BillingStatementIssue(expected_revision=revision, preview_token=token)
        with self.assertRaises(ValidationError):
            BillingStatementIssue(expected_revision=1, preview_token="invalid")

    def test_cancellation_reason(self):
        self.assertEqual(
            BillingStatementCancel(expected_revision=2, reason=" correction ").reason,
            "correction",
        )
        with self.assertRaises(ValidationError):
            BillingStatementCancel(expected_revision=2, reason="   ")

    def test_snapshot_reconciliation(self):
        row = BillingStatementItemSnapshot(**line())
        self.assertEqual(row.outstanding_amount, Decimal("500.00"))
        for amount in ("499.99", "0", "-1", "500.001", "NaN"):
            with self.subTest(amount=amount), self.assertRaises(ValidationError):
                BillingStatementItemSnapshot(**line(outstanding_amount=amount))

    def test_exact_totals_and_duplicate_rows(self):
        a = BillingStatementItemSnapshot(**line())
        b = BillingStatementItemSnapshot(**line(line_number=2))
        validate_snapshot_total([a, b], Decimal("1000.00"))
        with self.assertRaises(ValueError):
            validate_snapshot_total([a, b], Decimal("999.99"))
        with self.assertRaises(ValueError):
            validate_snapshot_total([a, a], Decimal("1000.00"))

    def test_preview_matches_selected_invoices_and_period(self):
        a = BillingStatementItemSnapshot(**line())
        b = BillingStatementItemSnapshot(**line(line_number=2))
        values = sample(invoice_ids=[a.invoice_id, b.invoice_id])
        extra = {
            "customer_snapshot": {"name": "ร้านตัวอย่าง"},
            "company_snapshot": {"name": "บริษัทตัวอย่าง"},
            "total_amount": "1000.00",
            "items": [a, b],
            "preview_token": "b" * 64,
        }
        result = BillingStatementPreview(**values, **extra)
        self.assertEqual(result.model_dump(mode="json")["total_amount"], "1000.00")
        with self.assertRaises(ValidationError):
            BillingStatementPreview(
                **{**values, "invoice_ids": [a.invoice_id, uuid4()]}, **extra
            )
        with self.assertRaises(ValidationError):
            BillingStatementPreview(
                **{**values, "period_start": date(2026, 12, 11)}, **extra
            )
