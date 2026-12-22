from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import ActiveMixin, TimestampMixin, UUIDMixin


class CatalogItemUnit(
    UUIDMixin,
    TimestampMixin,
    ActiveMixin,
    Base,
):
    __tablename__ = "catalog_item_units"

    __table_args__ = (
        UniqueConstraint(
            "catalog_item_id",
            "packaging_code",
            name="uq_catalog_item_packaging_code",
        ),
        UniqueConstraint(
            "catalog_item_id",
            "id",
            name="uq_catalog_item_unit_identity",
        ),
        ForeignKeyConstraint(
            ["catalog_item_id", "parent_item_unit_id"],
            ["catalog_item_units.catalog_item_id", "catalog_item_units.id"],
            name="fk_catalog_item_unit_parent",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "quantity_per_parent > 0",
            name="ck_item_unit_quantity_positive",
        ),
        CheckConstraint(
            "base_quantity > 0",
            name="ck_item_unit_base_quantity_positive",
        ),
        CheckConstraint(
            "selling_price IS NULL OR selling_price >= 0",
            name="ck_item_unit_price_nonnegative",
        ),
        CheckConstraint(
            "parent_item_unit_id IS NULL OR parent_item_unit_id != id",
            name="ck_item_unit_no_self_parent",
        ),
        CheckConstraint(
            "parent_item_unit_id IS NOT NULL OR "
            "(quantity_per_parent = 1 AND base_quantity = 1)",
            name="ck_item_unit_root_quantity",
        ),
    )

    catalog_item_id: Mapped[UUID] = mapped_column(
        ForeignKey("catalog_items.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    unit_id: Mapped[UUID] = mapped_column(
        ForeignKey("units.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    packaging_code: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    parent_item_unit_id: Mapped[UUID | None] = mapped_column(
        nullable=True,
        index=True,
    )

    quantity_per_parent: Mapped[int] = mapped_column(
        Integer,
        default=1,
        nullable=False,
    )

    base_quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    selling_price: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 4),
        nullable=True,
    )

    is_sellable: Mapped[bool] = mapped_column(
        default=True,
        server_default="true",
        nullable=False,
    )
