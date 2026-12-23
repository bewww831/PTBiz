from decimal import Decimal
from unittest import TestCase
from uuid import uuid4

from pydantic import ValidationError

from app.schemas.sales import SalesOrderCreate, SalesOrderItemCreate


class TestSalesSchemas(TestCase):
    def test_catalogue_item_uses_backend_price_by_default(self):
        item = SalesOrderItemCreate(
            catalog_item_id=uuid4(),
            catalog_item_unit_id=uuid4(),
            quantity=12,
        )
        self.assertIsNone(item.unit_price)

    def test_manual_service(self):
        item = SalesOrderItemCreate(
            item_name="บริการชุบสีทอง",
            unit_name="ชิ้น",
            quantity=5,
            unit_price="2.50",
        )
        self.assertEqual(item.unit_price, Decimal("2.50"))

    def test_manual_requires_price_and_names(self):
        with self.assertRaises(ValidationError):
            SalesOrderItemCreate(quantity=5)

    def test_partial_catalogue_reference_rejected(self):
        with self.assertRaises(ValidationError):
            SalesOrderItemCreate(catalog_item_id=uuid4(), quantity=1)

    def test_no_client_supplied_total(self):
        with self.assertRaises(ValidationError):
            SalesOrderItemCreate(
                item_name="Service",
                unit_name="ชิ้น",
                quantity=1,
                unit_price="10",
                line_total="0",
            )

    def test_fractional_quantity_and_negative_price_rejected(self):
        for quantity, price in [(1.5, "1"), (1, "-1"), (True, "1")]:
            with self.subTest(quantity=quantity, price=price):
                with self.assertRaises(ValidationError):
                    SalesOrderItemCreate(
                        item_name="Service",
                        unit_name="ชิ้น",
                        quantity=quantity,
                        unit_price=price,
                    )

    def test_order_validates_terms(self):
        base = {
            "customer_id": uuid4(),
            "order_date": "2026-12-22",
            "items": [
                {
                    "item_name": "Service",
                    "unit_name": "ชิ้น",
                    "quantity": 5,
                    "unit_price": "10",
                }
            ],
        }
        self.assertEqual(SalesOrderCreate(**base).discount_value, 0)
        for extra in [
            {"vat_rate": "7"},
            {"vat_enabled": True, "vat_rate": "101"},
            {"discount_type": "percentage", "discount_value": "101"},
            {"discount_type": "amount", "discount_value": "0.001"},
            {"due_date": "2026-12-21"},
            {"total_amount": "0"},
        ]:
            with self.subTest(extra=extra):
                with self.assertRaises(ValidationError):
                    SalesOrderCreate(**base, **extra)
