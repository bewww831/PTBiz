from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel

ReportKind = Literal["sales", "receivables", "payments", "returns"]
SalesGroup = Literal["date", "customer", "salesman", "product"]


class ReportColumn(BaseModel):
    key: str
    label: str
    kind: Literal["text", "money", "integer"] = "text"
    total: bool = False


class BusinessReport(BaseModel):
    kind: ReportKind
    title: str
    group: SalesGroup
    date_from: date | None
    date_to: date | None
    calculated_at: datetime
    balance_as_of: date | None = None
    search: str = ""
    note: str
    columns: list[ReportColumn]
    rows: list[dict[str, str]]
    totals: dict[str, str]
