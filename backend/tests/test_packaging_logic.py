from decimal import Decimal
from uuid import uuid4

import pytest

from app.core.exceptions import (
    BusinessValidationError,
    ConflictError,
)
from app.models.catalog_item import CatalogItem
from app.models.catalog_item_unit import CatalogItemUnit
from app.services.catalog_item_unit_service import (
    recalculate_packaging,
    validate_packaging,
)


def make_item(item_type="product"):
    return CatalogItem(
        id=uuid4(),
        code="TEST-001",
        name="Test Item",
        item_type=item_type,
        is_active=True,
    )


def make_unit(
    item,
    code,
    quantity=1,
    parent=None,
    price="10.00",
    active=True,
    sellable=True,
):
    return CatalogItemUnit(
        id=uuid4(),
        catalog_item_id=item.id,
        unit_id=uuid4(),
        packaging_code=code,
        parent_item_unit_id=(parent.id if parent else None),
        quantity_per_parent=quantity,
        base_quantity=1,
        selling_price=(Decimal(price) if price is not None else None),
        is_active=active,
        is_sellable=sellable,
    )


def make_hierarchy():
    item = make_item()

    piece = make_unit(item, "PCS")

    dozen = make_unit(
        item,
        "DOZEN",
        quantity=12,
        parent=piece,
        price="100.00",
    )

    box = make_unit(
        item,
        "BOX",
        quantity=12,
        parent=dozen,
        price="1100.00",
    )

    bundle = make_unit(
        item,
        "BUNDLE",
        quantity=4,
        parent=box,
        price="4200.00",
    )

    return item, piece, dozen, box, bundle


def test_base_quantity_calculation():
    item, piece, dozen, box, bundle = make_hierarchy()

    recalculate_packaging(
        item,
        [piece, dozen, box, bundle],
    )

    assert piece.base_quantity == 1
    assert dozen.base_quantity == 12
    assert box.base_quantity == 144
    assert bundle.base_quantity == 576


def test_recalculate_dependent_units():
    item, piece, dozen, box, bundle = make_hierarchy()

    box.quantity_per_parent = 6

    recalculate_packaging(
        item,
        [piece, dozen, box, bundle],
    )

    assert box.base_quantity == 72
    assert bundle.base_quantity == 288


def test_prices_remain_independent():
    item, piece, dozen, box, bundle = make_hierarchy()

    box.quantity_per_parent = 6

    recalculate_packaging(
        item,
        [piece, dozen, box, bundle],
    )

    assert dozen.selling_price == Decimal("100.00")
    assert box.selling_price == Decimal("1100.00")
    assert bundle.selling_price == Decimal("4200.00")


def test_multiple_base_units_rejected():
    item = make_item()

    first = make_unit(item, "PCS")
    second = make_unit(item, "PCS-2")

    with pytest.raises(BusinessValidationError):
        validate_packaging(item, [first, second])


def test_duplicate_packaging_codes_rejected():
    item = make_item()

    piece = make_unit(item, "PCS")
    duplicate = make_unit(
        item,
        "PCS",
        quantity=12,
        parent=piece,
    )

    with pytest.raises(ConflictError):
        validate_packaging(item, [piece, duplicate])


def test_circular_reference_rejected():
    item, piece, dozen, box, bundle = make_hierarchy()

    dozen.parent_item_unit_id = bundle.id

    with pytest.raises(
        BusinessValidationError,
        match="Circular",
    ):
        validate_packaging(
            item,
            [piece, dozen, box, bundle],
        )


def test_invalid_parent_rejected():
    item = make_item()

    piece = make_unit(item, "PCS")

    box = make_unit(
        item,
        "BOX",
        quantity=12,
        parent=piece,
    )

    box.parent_item_unit_id = uuid4()

    with pytest.raises(BusinessValidationError):
        validate_packaging(item, [piece, box])


def test_inactive_parent_rejected():
    item, piece, dozen, box, bundle = make_hierarchy()

    dozen.is_active = False

    with pytest.raises(BusinessValidationError):
        validate_packaging(
            item,
            [piece, dozen, box, bundle],
        )


def test_missing_product_price_rejected():
    item = make_item()

    piece = make_unit(item, "PCS", price=None)

    with pytest.raises(BusinessValidationError):
        validate_packaging(item, [piece])


def test_non_sellable_unit_can_have_no_price():
    item = make_item()

    piece = make_unit(
        item,
        "PCS",
        price=None,
        sellable=False,
    )

    result = validate_packaging(item, [piece])

    assert result[piece.id] == 1


def test_service_price_can_be_optional():
    item = make_item("service")

    piece = make_unit(item, "PCS", price=None)

    result = validate_packaging(item, [piece])

    assert result[piece.id] == 1


def test_service_packaging_hierarchy_rejected():
    item = make_item("service")

    piece = make_unit(item, "PCS")

    box = make_unit(
        item,
        "BOX",
        quantity=12,
        parent=piece,
    )

    with pytest.raises(BusinessValidationError):
        validate_packaging(item, [piece, box])


def test_quantity_overflow_rejected():
    item = make_item()

    piece = make_unit(item, "PCS")

    box = make_unit(
        item,
        "BOX",
        quantity=2_147_483_647,
        parent=piece,
    )

    bundle = make_unit(
        item,
        "BUNDLE",
        quantity=2,
        parent=box,
    )

    with pytest.raises(BusinessValidationError):
        validate_packaging(
            item,
            [piece, box, bundle],
        )
