"""Excel and PDF exports from one complete, filtered report snapshot."""

from decimal import Decimal
from html import escape
from io import BytesIO

from app.schemas.business_report import BusinessReport
from app.services.business_report_calculation import MAX_PDF_ROWS


def report_period(report: BusinessReport) -> str:
    if report.balance_as_of:
        return f"Current balance as of {report.balance_as_of}"
    return f"{report.date_from} to {report.date_to}"


def export_xlsx(report: BusinessReport) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Report"
    header = 6
    metadata = [
        report.title,
        report_period(report),
        report.note,
        f"Generated: {report.calculated_at.isoformat()}",
        f"Search: {report.search or 'All'}",
    ]
    for index, value in enumerate(metadata, 1):
        sheet.cell(index, 1, value).data_type = "s"
    for j, column in enumerate(report.columns, 1):
        sheet.cell(header, j, column.label).data_type = "s"

    def value_cell(row, j, value, kind):
        cell = sheet.cell(row, j)
        if kind in ("money", "integer") and value != "":
            number = Decimal(value)
            # Excel stores ~15 significant digits. Preserve oversized amounts
            # as exact text instead of silently losing satang.
            if len(number.as_tuple().digits) <= 15:
                cell.value = number
                cell.number_format = "#,##0.00" if kind == "money" else "0"
            else:
                cell.value = value
                cell.data_type = "s"
        else:
            cell.value = value
            cell.data_type = "s"  # even strings beginning =, +, -, @
        cell.alignment = Alignment(vertical="top", wrap_text=True)

    for row_index, row in enumerate(report.rows, header + 1):
        for j, column in enumerate(report.columns, 1):
            value_cell(row_index, j, row[column.key], column.kind)
    total_row = header + len(report.rows) + 1
    for j, column in enumerate(report.columns, 1):
        value = report.totals.get(column.key, "TOTAL" if j == 1 else "")
        value_cell(
            total_row, j, value, column.kind if column.key in report.totals else "text"
        )
    for row in (header, total_row):
        for cell in sheet[row]:
            cell.fill = PatternFill("solid", fgColor="163653")
            cell.font = Font(color="FFFFFF", bold=True)
    for j, col in enumerate(report.columns, 1):
        sheet.column_dimensions[get_column_letter(j)].width = (
            25 if col.kind == "text" else 18
        )
    sheet.freeze_panes = "A7"
    if report.rows:
        sheet.auto_filter.ref = (
            f"A6:{get_column_letter(len(report.columns))}{total_row - 1}"
        )
    stream = BytesIO()
    workbook.save(stream)
    return stream.getvalue()


def build_report_html(
    report: BusinessReport, company_name: str, fonts: str = ""
) -> str:
    if len(report.rows) > MAX_PDF_ROWS:
        raise ValueError("PDF limit is 500 rows. Narrow the report or download Excel.")
    e = escape

    def cell(value, kind):
        if kind == "money" and value:
            value = f"{Decimal(value):,.2f}"
        return f'<td class="{"num" if kind != "text" else ""}">{e(value)}</td>'

    headings = "".join(f"<th>{e(c.label)}</th>" for c in report.columns)
    body = "".join(
        "<tr>" + "".join(cell(row[c.key], c.kind) for c in report.columns) + "</tr>"
        for row in report.rows
    )
    if not body:
        body = f'<tr><td colspan="{len(report.columns)}">No matching records</td></tr>'
    totals = "".join(
        cell(
            report.totals.get(c.key, "TOTAL" if index == 0 else ""),
            c.kind if c.key in report.totals else "text",
        )
        for index, c in enumerate(report.columns)
    )
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>{fonts}
@page {{size:A4 landscape; margin:10mm; @bottom-right {{content:counter(page);}}}}
* {{box-sizing:border-box;}} body {{font-family:PTThai,PTLatin,sans-serif;
font-size:9pt;color:#111;margin:0;}} h1 {{font-size:16pt;margin:0;}}
p {{margin:4px 0;}} table {{width:100%;border-collapse:collapse;table-layout:auto;}}
thead {{display:table-header-group;}} th,td {{border:1px solid #bbb;
padding:4px;overflow-wrap:anywhere;}} th {{background:#e8ebef;text-align:left;}}
tr {{break-inside:avoid;}} .num {{text-align:right;}} .total {{font-weight:bold;
background:#e8ebef;}}</style></head><body>
<h1>{e(company_name)} — {e(report.title)}</h1>
<p>{e(report_period(report))} · Internal management report</p>
<p>{e(report.note)}</p><p>Search: {e(report.search or "All")} ·
Generated: {e(report.calculated_at.isoformat(timespec="seconds"))}</p>
<table><thead><tr>{headings}</tr></thead><tbody>{body}
<tr class="total">{totals}</tr></tbody></table></body></html>"""


def export_pdf(report: BusinessReport, company: dict) -> bytes:
    from playwright.sync_api import Error, sync_playwright

    from app.services.invoice_pdf import PDF_SLOTS, PdfUnavailable, _fonts

    html = build_report_html(
        report, str(company.get("name_th") or company.get("name") or "PTBiz"), _fonts()
    )
    if not PDF_SLOTS.acquire(blocking=False):
        raise PdfUnavailable("PDF generation is busy. Please try again.")
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            try:
                page = browser.new_page()
                page.route("http://**/*", lambda route: route.abort())
                page.route("https://**/*", lambda route: route.abort())
                page.emulate_media(media="print")
                page.set_content(html, wait_until="load", timeout=30000)
                page.evaluate("document.fonts.ready")
                return page.pdf(
                    format="A4",
                    landscape=True,
                    print_background=True,
                    prefer_css_page_size=True,
                )
            finally:
                browser.close()
    except Error as exc:
        raise PdfUnavailable(
            "Unable to export PDF. Check Chromium installation."
        ) from exc
    finally:
        PDF_SLOTS.release()
