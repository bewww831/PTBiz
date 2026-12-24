from datetime import date

from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.models.document_sequence import DocumentSequence


def next_document_number(db: Session, document_type: str, document_date: date) -> str:
    """Allocate a number inside the caller's transaction. Never commit here."""
    if document_type not in {"INV", "BILL", "CN", "RET", "PAY", "BAT"}:
        raise ValueError("Unsupported document type")
    period = f"{document_date.year:04d}{document_date.month:02d}"
    dialect = db.get_bind().dialect.name
    if dialect == "postgresql":
        insert = postgres_insert
    elif dialect == "sqlite":
        insert = sqlite_insert
    else:
        raise RuntimeError("Unsupported document-number database dialect")

    stmt = insert(DocumentSequence).values(
        document_type=document_type, period=period, last_number=1
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=["document_type", "period"],
        set_={"last_number": DocumentSequence.last_number + 1},
    ).returning(DocumentSequence.last_number)
    number = db.execute(stmt).scalar_one()
    return f"{document_type}-{period}-{number:04d}"
