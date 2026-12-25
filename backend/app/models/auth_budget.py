"""Singleton row used to rate-limit credential verification across restarts."""

from sqlalchemy import BigInteger, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AuthCredentialBudget(Base):
    __tablename__ = "auth_credential_budget"
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_auth_budget_singleton"),
        CheckConstraint("attempts >= 0", name="ck_auth_budget_attempts"),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    window_started: Mapped[int] = mapped_column(BigInteger, nullable=False)
    attempts: Mapped[int] = mapped_column(BigInteger, nullable=False)
