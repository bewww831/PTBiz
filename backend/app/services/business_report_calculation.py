"""Pure report helpers. All calculations use Decimal, not float."""

from collections.abc import Iterable
from datetime import date
from decimal import Decimal, localcontext

from app.schemas.business_report import ReportColumn

MAX_ROWS = 5000
MAX_PDF_ROWS = 500


def amount(value: Decimal) -> str:
    return format(value, ".2f")


def age_bucket(due: date, today: date) -> str:
    days = (today - due).days
    if days <= 0:
        return "current"
    if days <= 30:
        return "age_30"
    if days <= 60:
        return "age_60"
    if days <= 90:
        return "age_90"
    return "age_91"


def summarize(columns: list[ReportColumn], rows: list[dict[str, str]]):
    with localcontext() as ctx:
        ctx.prec = 60
        return {
            col.key: (
                str(sum(int(row[col.key]) for row in rows))
                if col.kind == "integer"
                else amount(sum((Decimal(row[col.key]) for row in rows), Decimal(0)))
            )
            for col in columns
            if col.total
        }


def select_rows(
    columns: list[ReportColumn], rows: Iterable[dict[str, str]], search: str
):
    term = search.casefold().strip()
    keys = [col.key for col in columns if col.kind == "text"]
    result = []
    for row in rows:
        if term and not any(term in row[k].casefold() for k in keys):
            continue
        result.append(row)
        if len(result) > MAX_ROWS:
            raise ValueError(
                "Report exceeds 5,000 rows. Narrow the date range or search."
            )
    return result


def group_movements(movements):
    """(identity, label, sales, returns), with stable identity for renamed records."""
    groups = {}
    with localcontext() as ctx:
        ctx.prec = 60
        for key, label, sale, credit in movements:
            _, a, b = groups.get(key, (label, Decimal(0), Decimal(0)))
            groups[key] = (label, a + sale, b + credit)
        return [
            {
                "label": label,
                "sales": amount(sale),
                "returns": amount(credit),
                "net_sales": amount(sale - credit),
            }
            for label, sale, credit in sorted(
                groups.values(), key=lambda x: (x[0], x[1], x[2])
            )
        ]
