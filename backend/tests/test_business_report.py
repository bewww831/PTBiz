from datetime import UTC, date, datetime
from decimal import Decimal
from io import BytesIO

from openpyxl import load_workbook

from app.schemas.business_report import BusinessReport, ReportColumn
from app.services.business_report_calculation import (
    age_bucket,
    group_movements,
    select_rows,
    summarize,
)
from app.services.business_report_export import build_report_html, export_xlsx

D = Decimal


def test_group_and_return_only():
    rows = group_movements(
        [
            (1, "Old", D("1000.01"), D("0")),
            (1, "New", D("0"), D("200.01")),
            (2, "Direct", D("500"), D("0")),
            (3, "Return only", D("0"), D("15")),
        ]
    )
    assert len(rows) == 3
    assert {r["label"]: r["net_sales"] for r in rows} == {
        "New": "800.00",
        "Direct": "500.00",
        "Return only": "-15.00",
    }
    columns = [
        ReportColumn(key="label", label="Customer"),
        ReportColumn(key="net_sales", label="Total", kind="money", total=True),
    ]
    assert summarize(columns, rows) == {"net_sales": "1285.00"}
    assert summarize(columns, select_rows(columns, rows, "new")) == {
        "net_sales": "800.00"
    }


def test_age_boundaries():
    today = date(2026, 12, 31)
    from datetime import timedelta

    for days, label in [
        (-1, "current"),
        (0, "current"),
        (1, "age_30"),
        (30, "age_30"),
        (31, "age_60"),
        (60, "age_60"),
        (61, "age_90"),
        (90, "age_90"),
        (91, "age_91"),
    ]:
        assert age_bucket(today - timedelta(days=days), today) == label


def report():
    return BusinessReport(
        kind="sales",
        title="Test",
        group="customer",
        date_from=date(2026, 12, 1),
        date_to=date(2026, 12, 31),
        calculated_at=datetime.now(UTC),
        note="Test & safe",
        search="=1+1",
        columns=[
            ReportColumn(key="label", label="Customer"),
            ReportColumn(key="net", label="Net", kind="money", total=True),
        ],
        rows=[{"label": "=1+1 <script>", "net": "100.25"}],
        totals={"net": "100.25"},
    )


def test_excel_numeric_and_not_formula():
    wb = load_workbook(BytesIO(export_xlsx(report())))
    sheet = wb.active
    assert sheet["A7"].data_type == "s"
    assert sheet["A7"].value == "=1+1 <script>"
    assert sheet["B7"].data_type == "n"
    assert sheet["B7"].value == 100.25
    assert sheet["B8"].value == 100.25
    assert sheet["A5"].data_type == "s"


def test_html_escape():
    html = build_report_html(report(), "PTBiz <Company>")
    assert "&lt;script&gt;" in html and "<script>" not in html
    assert "PTBiz &lt;Company&gt;" in html
    assert "100.25" in html
