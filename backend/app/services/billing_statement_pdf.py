"""Thai A4 billing statement from stored document snapshots, never live balances."""

from decimal import Decimal, localcontext
from typing import TYPE_CHECKING

from app.services.invoice_pdf import (
    CSS,
    PDF_SLOTS,
    PdfUnavailable,
    _date,
    _e,
    _field,
    _fonts,
    _logo,
    _money,
    _total,
    thai_baht,
)

if TYPE_CHECKING:
    from app.schemas.billing_statement import BillingStatementFullRead

TITLE = "ใบวางบิล"
BILLING_CSS = """
@page {
    @bottom-right {
        content: "Page " counter(page) " / " counter(pages);
        font-family: PTLatin, sans-serif; font-size: 8pt; color: #555;
    }
}
.header { grid-template-columns: 27mm 1fr 51mm; }
.items th, .items td { padding: 1.7mm 1mm; font-size: 9pt; }
.items .repeat { font-size: 9pt; }
.summary { grid-template-columns: 43% 57%; }
.total-row { grid-template-columns: 1fr 44mm; gap: 1mm; }
.total-row.final { font-size: 11pt; }
.signatures { grid-template-columns: repeat(2, 1fr); }
.signatures:empty { display: none; }
.note { border: 0.25mm solid #888; padding: 2mm; margin: 2mm 0;
    white-space: pre-wrap; overflow-wrap: anywhere; }
.notice { font-size: 9pt; color: #555; margin: 2mm 0; }
.draft { border: 0.4mm solid #777; text-align: center; padding: 1mm;
    font-weight: 700; margin-bottom: 2mm; }
"""


def build_billing_statement_html(
    record: "BillingStatementFullRead", *, batch_notice: str | None = None
) -> str:
    company = record.company_snapshot
    customer = record.customer_snapshot
    name = company.get("name_th") or company.get("name")
    company_lines = [
        company.get("address"),
        f"เลขประจำตัวผู้เสียภาษี {company['tax_id']}" if company.get("tax_id") else "",
        f"โทร. {company['phone']}" if company.get("phone") else "",
        f"แฟกซ์ {company['fax']}" if company.get("fax") else "",
    ]
    company_text = "\n".join(_e(x) for x in company_lines if x)
    draft = record.status == "draft"
    cancelled = record.status == "cancelled"
    ref = _e(record.billing_statement_number or f"ร่าง {str(record.id)[:8]}")
    state = " · ยกเลิก" if cancelled else " · ฉบับร่าง" if draft else ""
    left = "".join(
        [
            _field("รหัสลูกค้า", customer.get("code")),
            _field("ลูกค้า", customer.get("name"), True),
            _field("ที่อยู่", customer.get("billing_address")),
            _field("โทร.", customer.get("phone")),
            _field("เลขผู้เสียภาษี", customer.get("tax_id")),
            _field("สาขา", customer.get("branch_code")),
        ]
    )
    right = "".join(
        [
            _field("เลขที่", record.billing_statement_number or "ยังไม่ออกเลขที่", True),
            _field("วันที่วางบิล", _date(record.billing_date)),
            _field("ครบกำหนด", _date(record.due_date)),
            _field(
                "รอบวางบิล",
                f"{_date(record.period_start)} - {_date(record.period_end)}",
            ),
        ]
    )
    rows = []
    for item in sorted(record.items, key=lambda row: row.line_number):
        # Only values from the saved statement's immutable line snapshots.
        amounts = (
            item.original_total_amount,
            item.total_returned_amount,
            item.total_paid_amount,
            item.outstanding_amount,
        )
        cells = "".join(f'<td class="num">{_money(a)}</td>' for a in amounts)
        rows.append(
            f'<tr><td class="serial">{item.line_number}</td>'
            f'<td class="desc">{_e(item.invoice_number)}</td>'
            f'<td class="unit">{_date(item.invoice_date)}</td>'
            f'<td class="unit">{_date(item.due_date)}</td>{cells}</tr>'
        )
    with localcontext() as ctx:
        ctx.prec = 50
        gross = sum((i.original_total_amount for i in record.items), Decimal(0))
        returned = sum((i.total_returned_amount for i in record.items), Decimal(0))
        paid = sum((i.total_paid_amount for i in record.items), Decimal(0))
        if gross - returned - paid != record.total_amount:
            raise ValueError("Saved billing statement amounts do not reconcile")
    if batch_notice:
        label = "ยอดตามชุดวางบิล"
    elif cancelled:
        label = "ยอดเดิมที่ยกเลิก"
    elif draft:
        label = "ยอดตามฉบับร่าง"
    else:
        label = "ยอดวางบิลทั้งสิ้น"
    totals = "".join(
        [
            _total("รวมยอดใบส่งของ", gross),
            _total("หักยอดคืนสินค้า", returned),
            _total("หักยอดชำระแล้ว", paid),
            _total(label, record.total_amount, True),
        ]
    )
    warning = ""
    if draft:
        warning = '<div class="draft">ฉบับร่าง - ยังไม่ออกเอกสาร ห้ามใช้เรียกเก็บเงิน</div>'
    elif cancelled:
        warning = (
            '<div class="cancelled">เอกสารยกเลิก - ห้ามใช้เรียกเก็บเงิน</div>'
            f'<div class="note">เหตุผลการยกเลิก: {_e(record.cancellation_reason)}</div>'
        )
    if batch_notice:
        warning += f'<div class="draft">{_e(batch_notice)}</div>'
    sections = "".join(
        f'<div class="note"><strong>{label_text}</strong>\n{_e(value)}</div>'
        for label_text, value in (
            ("หมายเหตุ", record.notes),
            ("รายละเอียดการชำระเงิน", record.payment_instructions),
        )
        if value
    )
    signatures = "".join(
        f'<div class="signature"><div class="line">{label_text}</div>'
        "<small>วันที่ ____ / ____ / ____</small></div>"
        for label_text in ("ผู้วางบิล", "ผู้รับวางบิล")
    )
    if draft or cancelled:
        signatures = ""
    words = _e(thai_baht(record.total_amount))
    notice = (
        "ยอดตามข้อมูลที่บันทึกในฉบับร่าง อาจเปลี่ยนแปลงก่อนออกเอกสาร"
        if draft
        else "ยอดตามเอกสารเดิม ณ วันที่ออกใบวางบิล ไม่ใช่ยอดคงค้างปัจจุบัน"
    )
    if batch_notice:
        notice = batch_notice
    return f"""<!doctype html>
<html lang="th"><head><meta charset="utf-8">
<title>{TITLE} {ref}</title><style>{_fonts()}{CSS}{BILLING_CSS}</style></head>
<body><section class="copy">
<div class="header">
    <div>{_logo()}</div>
    <div class="company"><strong>{_e(name)}</strong>{company_text}</div>
    <div class="doc-heading">{TITLE}<small>{ref}{state}</small></div>
</div>
{warning}
<div class="info"><div>{left}</div><div>{right}</div></div>
<table class="items">
<colgroup><col style="width:5%"><col style="width:19%">
<col style="width:11%"><col style="width:11%">
<col style="width:13%"><col style="width:12%">
<col style="width:12%"><col style="width:17%"></colgroup>
<thead><tr><th colspan="8" class="repeat">{TITLE} · {ref}{state} · บาท</th></tr>
<tr><th>ลำดับ</th><th>เลขที่ใบส่งของ</th><th>วันที่ใบส่งของ</th>
<th>ครบกำหนด</th><th>ยอดเดิม</th><th>คืนสินค้า</th>
<th>ชำระแล้ว</th><th>ยอดวางบิล</th></tr></thead>
<tbody>{"".join(rows)}</tbody>
</table>
<div class="summary">
<div class="notes"><div class="notes-text">จำนวนเงินเป็นตัวอักษร{state}</div>
<div class="words">({words})</div></div><div class="totals">{totals}</div>
</div>
{sections}
<div class="notice">{notice}</div>
<div class="signatures">{signatures}</div>
<div class="continuity">{TITLE} · {ref}{state}</div>
</section></body></html>"""


def render_billing_statement_pdf(
    record: "BillingStatementFullRead",
    *,
    executable_path: str | None = None,
) -> bytes:
    from playwright.sync_api import Error, sync_playwright

    html = build_billing_statement_html(record)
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
                    format="A4", print_background=True, prefer_css_page_size=True
                )
            finally:
                browser.close()
    except Error as exc:
        raise PdfUnavailable(
            "Unable to generate billing statement PDF. Check Chromium installation."
        ) from exc
    finally:
        PDF_SLOTS.release()
