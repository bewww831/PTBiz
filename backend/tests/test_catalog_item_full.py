from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.schemas.catalog_item_full import (
    CatalogItemFullCreate,
    PackagingCreate,
)


def make_product(units):
    return CatalogItemFullCreate(
        code="PRD-001",
        name="Plastic Tray",
        item_type="product",
        units=units,
    )


def make_piece():
    return PackagingCreate(
        unit_id=uuid4(),
        packaging_code="PCS",
        selling_price="10.00",
    )


def make_dozen():
    return PackagingCreate(
        unit_id=uuid4(),
        packaging_code="DOZEN",
        parent_packaging_code="PCS",
        quantity_per_parent=12,
        selling_price="100.00",
    )


def test_create_product_with_packaging():
    product = make_product([make_piece(), make_dozen()])

    assert len(product.units) == 2


def test_packaging_can_be_submitted_out_of_order():
    product = make_product([make_dozen(), make_piece()])

    assert len(product.units) == 2


def test_product_requires_packaging():
    with pytest.raises(ValidationError):
        make_product([])


def test_duplicate_packaging_codes():
    with pytest.raises(ValidationError):
        make_product([make_piece(), make_piece()])


def test_missing_parent_packaging():
    piece = make_piece()
    dozen = make_dozen()

    dozen.parent_packaging_code = "UNKNOWN"

    with pytest.raises(ValidationError):
        make_product([piece, dozen])


def test_product_requires_selling_price():
    piece = make_piece()
    piece.selling_price = None

    with pytest.raises(ValidationError):
        make_product([piece])


def test_product_requires_sellable_unit():
    piece = make_piece()
    piece.is_sellable = False

    with pytest.raises(ValidationError):
        make_product([piece])


def test_service_without_default_price():
    service = CatalogItemFullCreate(
        code="SVC-001",
        name="Gold Coating",
        item_type="service",
        units=[
            PackagingCreate(
                unit_id=uuid4(),
                packaging_code="PCS",
                selling_price=None,
            )
        ],
    )

    assert service.units[0].selling_price is None


def test_service_with_multiple_units_rejected():
    with pytest.raises(ValidationError):
        CatalogItemFullCreate(
            code="SVC-001",
            name="Gold Coating",
            item_type="service",
            units=[make_piece(), make_dozen()],
        )


def test_multiple_base_units_rejected():
    second = PackagingCreate(
        unit_id=uuid4(),
        packaging_code="BOX",
        selling_price="100.00",
    )

    with pytest.raises(ValidationError):
        make_product([make_piece(), second])
