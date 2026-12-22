from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.schemas.catalog_item import (
    CatalogItemCreate,
    CatalogItemUpdate,
)
from app.schemas.catalog_item_unit import (
    CatalogItemUnitCreate,
)
from app.schemas.category import CategoryCreate, CategoryUpdate
from app.schemas.unit import UnitCreate


def test_create_category():
    category = CategoryCreate(name="Plastic Products")
    assert category.name == "Plastic Products"


def test_empty_category_name():
    with pytest.raises(ValidationError):
        CategoryCreate(name="   ")


def test_category_name_cannot_be_null():
    with pytest.raises(ValidationError):
        CategoryUpdate(name=None)


def test_create_unit():
    unit = UnitCreate(
        code="pcs",
        name_th="ชิ้น",
        name_en="Piece",
    )
    assert unit.code == "PCS"


def test_create_product():
    product = CatalogItemCreate(
        code="prd-001",
        name="Plastic Tray",
        item_type="product",
    )
    assert product.code == "PRD-001"
    assert product.item_type == "product"


def test_create_service():
    service = CatalogItemCreate(
        code="svc-001",
        name="Gold Coating",
        item_type="service",
    )
    assert service.item_type == "service"


def test_invalid_item_type():
    with pytest.raises(ValidationError):
        CatalogItemCreate(
            code="TEST-001",
            name="Test Item",
            item_type="invalid",
        )


def test_cannot_update_item_type():
    with pytest.raises(ValidationError):
        CatalogItemUpdate(item_type="service")


def test_create_base_unit():
    unit = CatalogItemUnitCreate(
        unit_id=uuid4(),
        packaging_code="PCS",
        selling_price="10.00",
    )
    assert unit.quantity_per_parent == 1
    assert unit.selling_price == Decimal("10.00")


def test_create_dozen_unit():
    unit = CatalogItemUnitCreate(
        unit_id=uuid4(),
        packaging_code="DOZEN",
        parent_item_unit_id=uuid4(),
        quantity_per_parent=12,
        selling_price="100.00",
    )
    assert unit.quantity_per_parent == 12
    assert unit.selling_price == Decimal("100.00")


def test_negative_price_rejected():
    with pytest.raises(ValidationError):
        CatalogItemUnitCreate(
            unit_id=uuid4(),
            packaging_code="PCS",
            selling_price="-10.00",
        )


def test_zero_quantity_rejected():
    with pytest.raises(ValidationError):
        CatalogItemUnitCreate(
            unit_id=uuid4(),
            packaging_code="BOX",
            quantity_per_parent=0,
        )


def test_invalid_base_unit_quantity():
    with pytest.raises(ValidationError):
        CatalogItemUnitCreate(
            unit_id=uuid4(),
            packaging_code="PCS",
            quantity_per_parent=12,
        )


def test_client_cannot_set_base_quantity():
    with pytest.raises(ValidationError):
        CatalogItemUnitCreate(
            unit_id=uuid4(),
            packaging_code="PCS",
            base_quantity=999,
        )


def test_optional_service_price():
    unit = CatalogItemUnitCreate(
        unit_id=uuid4(),
        packaging_code="PCS",
        selling_price=None,
    )
    assert unit.selling_price is None
