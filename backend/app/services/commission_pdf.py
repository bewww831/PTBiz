"""Print current commission estimates, never a payout or tax document."""

from datetime import timedelta, timezone
from decimal import Decimal, localcontext

from app.schemas.commission import CommissionReport
from app.services.invoice_pdf import (
    CSS,
    PDF_SLOTS,
    PdfUnavailable,
    _date,
    _e,
    _fonts,
    _logo,
    _money,
    _rate,
    thai_baht,
)

TITLE = "รายงานค่าคอมมิชชั่นพนักงานขาย"
THAILAND = timezone(timedelta(hours=7))
MAX_PDF_INVOICES = 500
EXTRA_CSS = """
@page {
    size: A4 landscape;
    margin: 10mm;
    @bottom-right {
        content: "Page " counter(page) " / " counter(pages);
        font-family: PTLatin, sans-serif; font-size: 8pt; color: #555;
    }
}
body { width: 277mm; font-size: 9pt; }
.header { grid-template-columns: 27mm 1fr 83mm; }
.doc-heading { font-size: 16pt; }
.meta { border: 0.25mm solid #aaa; padding: 2mm 3mm;
    margin-bottom: 3mm; overflow-wrap: anywhere; }
.items th, .items td { padding: 1.4mm 1mm; font-size: 9pt; }
.items .repeat { font-size: 9pt; }
.report-summary { margin-bottom: 4mm; }
.report-summary th { background: #e8ebef; }
.items tfoot td { background: #e8ebef; font-weight: 700; }
.words-box { border: 0.25mm solid #888; padding: 3mm; margin-top: 2mm;
    overflow-wrap: anywhere; font-weight: 700; break-inside: avoid; }
.notice { margin: 2mm 0; color: #555; }
.signatures { grid-template-columns: repeat(2, 1fr); }
"""


def _validate_complete(report: CommissionReport) -> None:
    if (
        report.skip != 0
        or report.has_more
        or len(report.lines) != report.totals.invoice_count
        or len(report.lines) > MAX_PDF_INVOICES
    ):
        raise ValueError(
            "PDF requires the complete report (maximum 500 invoices). "
            "Narrow the billing date range or select one salesman."
        )
    with localcontext() as ctx:
        ctx.prec = 60
        for name in (
            "original_sales_ex_vat",
            "returned_sales_ex_vat",
            "net_sales_ex_vat",
            "commission_amount",
        ):
            total = getattr(report.totals, name)
            if sum((getattr(row, name) for row in report.lines), Decimal(0)) != total:
                raise ValueError("Commission report detail totals do not reconcile")
            if (
                sum((getattr(row, name) for row in report.salesmen), Decimal(0))
                != total
            ):
                raise ValueError("Commission report salesman totals do not reconcile")
        if sum(row.invoice_count for row in report.salesmen) != len(report.lines):
            raise ValueError("Commission report invoice counts do not reconcile")
        if len({row.event_key or row.invoice_id for row in report.lines}) != len(
            report.lines
        ):
            raise ValueError("Commission report contains duplicate invoices")


def build_commission_html(report: CommissionReport, company: dict) -> str:
    _validate_complete(report)
    if report.basis == "permanent_invoice_ledger_ex_vat":
        return build_ledger_html(report, company)
    company_text = "\n".join(
        _e(value)
        for value in (
            company.get("address"),
            f"เลขประจำตัวผู้เสียภาษี {company['tax_id']}" if company.get("tax_id") else "",
            f"โทร. {company['phone']}" if company.get("phone") else "",
        )
        if value
    )
    scope = "พนักงานขายทั้งหมด"
    if report.salesman_id:
        scope = (
            " / ".join(
                str(x)
                for x in (
                    report.salesmen[0].salesman_code,
                    report.salesmen[0].salesman_name,
                )
                if x
            )
            if report.salesmen
            else "พนักงานขายที่เลือก (ไม่มีรายการ)"
        )
    period = f"{_date(report.date_from)} - {_date(report.date_to)}"
    calculated = report.calculated_at.astimezone(THAILAND)
    timestamp = f"{_date(calculated)} {calculated:%H:%M:%S}"
    summaries = []
    for row in report.salesmen:
        amounts = (
            row.original_sales_ex_vat,
            row.returned_sales_ex_vat,
            row.net_sales_ex_vat,
            row.commission_amount,
        )
        summaries.append(
            f"<tr><td>{_e(row.salesman_code)} {_e(row.salesman_name)}</td>"
            f"<td>{_e(row.salesman_region)}</td>"
            f'<td class="num">{row.invoice_count}</td>'
            + "".join(f'<td class="num">{_money(a)}</td>' for a in amounts)
            + "</tr>"
        )
    if not summaries:
        summaries.append('<tr><td colspan="7" class="unit">ไม่มีรายการ</td></tr>')
    total = report.totals
    total_cells = "".join(
        f'<td class="num">{_money(a)}</td>'
        for a in (
            total.original_sales_ex_vat,
            total.returned_sales_ex_vat,
            total.net_sales_ex_vat,
            total.commission_amount,
        )
    )
    rows = []
    for line in report.lines:
        rows.append(
            f"<tr><td>{_e(line.billing_statement_number)}"
            f'<div class="code">{_date(line.billing_date)}</div></td>'
            f"<td>{_e(line.invoice_number)}"
            f'<div class="code">{_date(line.invoice_date)}</div></td>'
            f"<td>{_e(line.customer_code)} {_e(line.customer_name)}</td>"
            f"<td>{_e(line.salesman_code)} {_e(line.salesman_name)}</td>"
            f'<td class="num">{_money(line.original_sales_ex_vat)}</td>'
            f'<td class="num">{_money(line.returned_sales_ex_vat)}</td>'
            f'<td class="num">{_money(line.net_sales_ex_vat)}</td>'
            f'<td class="num">{_rate(line.commission_rate)}%</td>'
            f'<td class="num">{_money(line.commission_amount)}</td></tr>'
        )
    if not rows:
        rows.append('<tr><td colspan="9" class="unit">ไม่มีรายการ</td></tr>')
    # The shared formatter supports ordinary invoice-size Decimal values.
    # Keep a wide context for report totals of many invoices.
    with localcontext() as ctx:
        ctx.prec = 60
        words = _e(thai_baht(total.commission_amount))
    return f"""<!doctype html><html lang="th"><head><meta charset="utf-8">
<title>{TITLE}</title><style>{_fonts()}{CSS}{EXTRA_CSS}</style></head>
<body>
<div class="header"><div>{_logo()}</div>
<div class="company"><strong>{_e(company.get("name_th") or company.get("name"))}
</strong>{company_text}</div>
<div class="doc-heading">{TITLE}<small>Commission Report</small></div></div>
<div class="meta"><strong>{_e(scope)}</strong><br>
ช่วงวันที่วางบิล: {period}<br>
คำนวณ ณ วันที่: {timestamp} (เวลาไทย)</div>
<p class="notice">เฉพาะใบวางบิลที่ออกแล้ว
ยอดขายหลังหักส่วนลดและคืนสินค้า ไม่รวมภาษีมูลค่าเพิ่ม
รายงานนี้ไม่ใช่หลักฐานการจ่ายค่าคอมมิชชั่น</p>
<table class="items report-summary">
<colgroup><col style="width:25%"><col style="width:13%">
<col style="width:6%"><col style="width:14%"><col style="width:14%">
<col style="width:14%"><col style="width:14%"></colgroup>
<thead><tr><th colspan="7" class="repeat">สรุปตามพนักงานขาย · {period}</th></tr>
<tr><th>พนักงานขาย</th><th>เขตการขาย</th><th>จำนวนบิล</th>
<th>ยอดขาย</th><th>คืนสินค้า</th><th>ยอดขายสุทธิ</th><th>ค่าคอมมิชชั่น</th>
</tr></thead><tbody>{"".join(summaries)}
<tr><td colspan="2"><strong>รวมทั้งสิ้น</strong></td>
<td class="num">{total.invoice_count}</td>{total_cells}</tr>
</tbody></table>
<table class="items">
<colgroup><col style="width:13%"><col style="width:12%"><col style="width:15%">
<col style="width:13%"><col style="width:11%"><col style="width:10%">
<col style="width:11%"><col style="width:5%"><col style="width:10%"></colgroup>
<thead><tr><th colspan="9" class="repeat">{TITLE} · {_e(scope)} · {period}</th></tr>
<tr><th>ใบวางบิล / วันที่</th><th>ใบส่งของ / วันที่</th><th>ลูกค้า</th>
<th>พนักงานขาย</th><th>ยอดขาย</th><th>คืนสินค้า</th>
<th>ยอดสุทธิ</th><th>อัตรา</th><th>ค่าคอมมิชชั่น</th></tr></thead>
<tbody>{"".join(rows)}
<tr style="font-weight:700;background:#e8ebef"><td colspan="4">รวมทั้งสิ้น</td>
<td class="num">{_money(total.original_sales_ex_vat)}</td>
<td class="num">{_money(total.returned_sales_ex_vat)}</td>
<td class="num">{_money(total.net_sales_ex_vat)}</td><td></td>
<td class="num">{_money(total.commission_amount)}</td></tr></tbody></table>
<div class="words-box">รวมค่าคอมมิชชั่น {_money(total.commission_amount)} บาท
({words})</div>
<div class="signatures">
<div class="signature"><div class="line">ผู้จัดทำรายงาน</div>
<small>วันที่ ____ / ____ / ____</small></div>
<div class="signature"><div class="line">ผู้ตรวจสอบ</div>
<small>วันที่ ____ / ____ / ____</small></div></div>
</body></html>"""


def render_commission_pdf(
    report: CommissionReport,
    company: dict,
    *,
    executable_path: str | None = None,
) -> bytes:
    from playwright.sync_api import Error, sync_playwright

    html = build_commission_html(report, company)
    if not PDF_SLOTS.acquire(blocking=False):
        raise PdfUnavailable("PDF generation is busy. Please try again.")
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                headless=True, executable_path=executable_path
            )
            try:
                page = browser.new_page()
                page.route("http://**/*", lambda route: route.abort())
                page.route("https://**/*", lambda route: route.abort())
                page.emulate_media(media="print")
                page.set_content(html, wait_until="load", timeout=30000)
                page.evaluate("document.fonts.ready")
                logo = page.locator(".logo")
                if logo.count() and not logo.first.evaluate(
                    "(img) => img.complete && img.naturalWidth > 0"
                ):
                    raise ValueError("Unable to decode company-logo.png")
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
            "Unable to generate commission PDF. Check Chromium installation."
        ) from exc
    finally:
        PDF_SLOTS.release()


def build_ledger_html(report: CommissionReport, company: dict) -> str:
    """All-salesman overview then one new page per salesman, repeating headers."""
    labels = {
        "sale": "ขาย",
        "legacy": "ยอดยกมา",
        "return": "คืนสินค้า",
        "return_cancel": "ยกเลิกคืนสินค้า",
        "invoice_cancel": "ยกเลิกใบส่งของ",
    }
    title = _e(company.get("name_th") or company.get("name"))
    period = f"{_date(report.date_from)} - {_date(report.date_to)}"
    notice = (
        "ยอดขายสุทธิไม่รวม VAT หลังส่วนลดและคืนสินค้า ไม่ขึ้นกับการรับชำระเงิน · ไม่ใช่หลักฐานการจ่าย"
    )
    warning = (
        f'<p class="notice">ยังไม่ตรวจสอบยอดยกมา {report.pending_legacy_count} ใบส่งของ '
        "ไม่รวมในรายงานนี้</p>"
        if report.pending_legacy_count
        else ""
    )

    def heading(scope):
        return (
            f'<div class="header"><div>{_logo()}</div><div class="company">'
            f"<strong>{title}</strong>{_e(company.get('address') or '')}</div>"
            f'<div class="doc-heading">{TITLE}</div></div>'
            f'<div class="meta"><strong>{_e(scope)}</strong><br>'
            f"ช่วงวันที่บันทึก: {period}</div>"
            f'<p class="notice">{notice}</p>{warning}'
        )

    def total(net, commission):
        return (
            f'<p class="words-box">ยอดสุทธิ {_money(net)} บาท · '
            f"ค่าคอมมิชชั่น {_money(commission)} บาท</p>"
        )

    sections = []
    if report.salesman_id is None:
        rows = "".join(
            f"<tr><td>{_e(s.salesman_name)}</td><td>{_e(s.salesman_region or '')}</td>"
            f'<td class="num">{s.invoice_count}</td>'
            f'<td class="num">{_money(s.net_sales_ex_vat)}</td>'
            f'<td class="num">{_money(s.commission_amount)}</td></tr>'
            for s in report.salesmen
        )
        sections.append(
            heading("สรุปผู้บริหาร — พนักงานขายทั้งหมด")
            + '<table class="items"><thead><tr><th>พนักงานขาย</th><th>เขต</th>'
            "<th>จำนวนรายการ</th><th>ยอดสุทธิ</th><th>ค่าคอมมิชชั่น</th></tr></thead>"
            f"<tbody>{rows}</tbody></table>"
            + total(report.totals.net_sales_ex_vat, report.totals.commission_amount)
        )
    for salesman in report.salesmen:
        lines = sorted(
            (x for x in report.lines if x.salesman_id == salesman.salesman_id),
            key=lambda x: (
                x.batch_number or "",
                x.customer_code or "",
                x.customer_name,
                x.invoice_number,
                x.billing_date,
                x.event_key or "",
            ),
        )
        rows = "".join(
            f"<tr><td>{_e(x.batch_number or 'ไม่อยู่ในชุดวางบิล')}</td>"
            f"<td>{_e(x.customer_code or '')} {_e(x.customer_name)}</td>"
            f"<td>{_e(x.invoice_number)}</td><td>{_date(x.billing_date)}</td>"
            f"<td>{_e(labels.get(x.event_type, x.event_type))}</td>"
            f'<td class="num">{_money(x.net_sales_ex_vat)}</td>'
            f'<td class="num">{_rate(x.commission_rate)}%</td>'
            f'<td class="num">{_money(x.commission_amount)}</td></tr>'
            for x in lines
        )
        sections.append(
            heading(salesman.salesman_name)
            + '<table class="items"><thead><tr><th>ชุดวางบิลแรก</th>'
            "<th>ลูกค้า</th><th>ใบส่งของ</th>"
            "<th>วันที่บันทึก</th><th>ประเภท</th><th>ยอดสุทธิ</th><th>อัตรา</th>"
            "<th>ค่าคอมมิชชั่น</th></tr></thead>"
            f"<tbody>{rows}</tbody></table>"
            + total(salesman.net_sales_ex_vat, salesman.commission_amount)
        )
    if not sections:
        sections.append(heading("ไม่มีรายการ") + total(Decimal(0), Decimal(0)))
    body = "".join(
        f'<section class="ledger-section">{section}</section>' for section in sections
    )
    return (
        '<!doctype html><html lang="th"><head><meta charset="utf-8">'
        f"<title>{TITLE}</title>"
        f"<style>{_fonts()}{CSS}{EXTRA_CSS}"
        ".ledger-section + .ledger-section {break-before: page;} "
        "thead {display: table-header-group;} tr {break-inside: avoid;}</style></head>"
        f"<body>{body}</body></html>"
    )
