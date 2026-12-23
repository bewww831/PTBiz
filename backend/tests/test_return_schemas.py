from datetime import UTC, date, datetime
from decimal import Decimal
from unittest import TestCase
from uuid import uuid4

from pydantic import ValidationError

from app.schemas.sales_return import (
    ReturnPreviewRequest,
    SalesReturnCancel,
    SalesReturnCreate,
    SalesReturnFullRead,
)


def request_data():
    return {
        "invoice_id": str(uuid4()),
        "return_date": "2026-12-23",
        "reason": "  สินค้าชำรุด  ",
        "items": [{"invoice_item_id": str(uuid4()), "quantity": 2}],
    }


class TestReturnSchemas(TestCase):
    def test_valid_preview_request(self):
        request = ReturnPreviewRequest.model_validate(request_data())
        self.assertEqual(request.reason, "สินค้าชำรุด")
        self.assertEqual(request.items[0].quantity, 2)
        self.assertEqual(request.return_date, date(2026, 12, 23))

    def test_confirmation_requires_request_id(self):
        data = request_data()
        with self.assertRaises(ValidationError):
            SalesReturnCreate.model_validate(data)
        data["request_id"] = str(uuid4())
        self.assertEqual(
            str(SalesReturnCreate.model_validate(data).request_id),
            data["request_id"],
        )

    def test_invalid_quantities(self):
        for quantity in (0, -1, 1.5, True, "2", 2_147_483_648):
            data = request_data()
            data["items"][0]["quantity"] = quantity
            with self.subTest(quantity=quantity):
                with self.assertRaises(ValidationError):
                    ReturnPreviewRequest.model_validate(data)

    def test_duplicate_invoice_items(self):
        data = request_data()
        data["items"].append(data["items"][0].copy())
        with self.assertRaises(ValidationError):
            ReturnPreviewRequest.model_validate(data)

    def test_multiple_distinct_lines(self):
        data = request_data()
        data["items"].append({"invoice_item_id": str(uuid4()), "quantity": 1})
        self.assertEqual(len(ReturnPreviewRequest.model_validate(data).items), 2)

    def test_empty_items(self):
        data = request_data()
        data["items"] = []
        with self.assertRaises(ValidationError):
            ReturnPreviewRequest.model_validate(data)

    def test_missing_or_blank_reason(self):
        for reason in ("", "   ", None):
            data = request_data()
            data["reason"] = reason
            with self.subTest(reason=reason):
                with self.assertRaises(ValidationError):
                    ReturnPreviewRequest.model_validate(data)

    def test_reject_client_supplied_amounts_and_units(self):
        for field, value in (
            ("unit_price", "0"),
            ("unit_name", "กล่อง"),
            ("line_total", "0"),
            ("allocated_discount", "100"),
            ("allocated_tax", "0"),
        ):
            data = request_data()
            data["items"][0][field] = value
            with self.subTest(field=field):
                with self.assertRaises(ValidationError):
                    ReturnPreviewRequest.model_validate(data)

        for field in ("total_amount", "status", "return_number"):
            data = request_data()
            data[field] = "0"
            with self.subTest(field=field):
                with self.assertRaises(ValidationError):
                    ReturnPreviewRequest.model_validate(data)

    def test_invalid_uuid_or_date(self):
        for field, value in (
            ("invoice_id", "invalid"),
            ("return_date", "2026-02-30"),
        ):
            data = request_data()
            data[field] = value
            with self.subTest(field=field):
                with self.assertRaises(ValidationError):
                    ReturnPreviewRequest.model_validate(data)

    def test_cancellation_requires_reason(self):
        with self.assertRaises(ValidationError):
            SalesReturnCancel(reason="   ")
        self.assertEqual(SalesReturnCancel(reason="  Duplicate  ").reason, "Duplicate")

    def test_full_read_serializes_decimal_without_float(self):
        now = datetime.now(UTC)
        return_id = uuid4()
        invoice_id = uuid4()
        item = {
            "id": uuid4(),
            "sales_return_id": return_id,
            "invoice_item_id": uuid4(),
            "created_at": now,
            "updated_at": now,
            "line_number": 1,
            "original_line_number": 2,
            "item_type": "product",
            "item_code": "P001",
            "item_name": "ถาดพลาสติก",
            "unit_name": "โหล",
            "packaging_code": "DOZEN",
            "base_quantity": 12,
            "original_quantity": 10,
            "unit_price": Decimal("100.0000"),
            "quantity": 2,
            "line_subtotal": Decimal("200.00"),
            "allocated_discount": Decimal("10.00"),
            "allocated_tax": Decimal("13.30"),
            "line_total": Decimal("203.30"),
        }
        result = SalesReturnFullRead(
            id=return_id,
            created_at=now,
            updated_at=now,
            return_number="RET-202612-0001",
            request_id=uuid4(),
            invoice_id=invoice_id,
            invoice_number="INV-202612-0001",
            customer_id=uuid4(),
            customer_code="TEST001",
            customer_name="ร้านค้าตัวอย่าง",
            return_date=now.date(),
            reason="สินค้าชำรุด",
            notes=None,
            status="issued",
            issued_at=now,
            cancelled_at=None,
            cancellation_reason=None,
            subtotal=Decimal("200.00"),
            discount_amount=Decimal("10.00"),
            tax_amount=Decimal("13.30"),
            total_amount=Decimal("203.30"),
            items=[item],
        )
        serialized = result.model_dump(mode="json")
        self.assertEqual(serialized["total_amount"], "203.30")
        self.assertEqual(serialized["items"][0]["unit_price"], "100.0000")
