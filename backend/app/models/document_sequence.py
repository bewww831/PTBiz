from sqlalchemy import BigInteger, CheckConstraint, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class DocumentSequence(Base):
    """Transactionally allocated document counter, scoped by type and month."""

    __tablename__ = "document_sequences"
    __table_args__ = (
        CheckConstraint(
            "last_number >= 1", name="ck_document_sequences_positive_number"
        ),
    )

    document_type: Mapped[str] = mapped_column(String(12), primary_key=True)
    period: Mapped[str] = mapped_column(String(6), primary_key=True)
    last_number: Mapped[int] = mapped_column(BigInteger, nullable=False)
