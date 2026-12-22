from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import ActiveMixin, TimestampMixin, UUIDMixin


class Unit(UUIDMixin, TimestampMixin, ActiveMixin, Base):
    __tablename__ = "units"

    code: Mapped[str] = mapped_column(
        String(30),
        unique=True,
        nullable=False,
    )

    name_th: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    name_en: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )
