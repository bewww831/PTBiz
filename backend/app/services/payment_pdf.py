"""Thai A4 payment confirmation from the saved payment and allocations."""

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
    from app.schemas.payment import PaymentFullRead

TITLE = "ใบรับชำระเงิน"
METHODS = {
    "cash": "เงินสด",
    "bank_transfer": "เงินโอน",
    "cheque": "เช็ค (รับชำระแล้ว)",
    "other": "อื่น ๆ",
}


def build_payment_html(record: "PaymentFullRead") -> str:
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
            _field("เลขที่", record.payment_number, True),
            _field("วันที่รับชำระ", _date(record.payment_date)),
            _field("ชำระโดย", METHODS[record.payment_method]),
            _field("อ้างอิง", record.reference),
        ]
    )
    rows = []
    for index, allocation in enumerate(record.allocations, start=1):
        rows.append(
            "<tr>"
            f'<td class="serial">{index}</td>'
            f'<td class="desc">{_e(allocation.invoice_number)}</td>'
            f'<td class="unit">{_date(allocation.invoice_date)}</td>'
            f'<td class="num">{_money(allocation.amount)}</td>'
            "</tr>"
        )

    cancelled = record.status == "cancelled"
    state = " · ยกเลิก" if cancelled else ""
    warning = (
        '<div class="cancelled">เอกสารยกเลิก - ไม่มียอดรับชำระที่มีผล</div>'
        '<div class="long-note">เหตุผลการยกเลิก: '
        f"{_e(record.cancellation_reason)}</div>"
        if cancelled
        else ""
    )
    notes = _e(record.notes)
    long_note = ""
    if len(record.notes or "") > 350:
        long_note = f'<div class="long-note">หมายเหตุ: {notes}</div>'
        notes = "ดูหมายเหตุด้านบน"
    if not notes:
        notes = "-"
    total_label = "ยอดเดิมที่ยกเลิก" if cancelled else "ยอดรับชำระทั้งสิ้น"
    totals = _total(total_label, record.total_amount, True)
    signatures = "".join(
        f'<div class="signature"><div class="line">{label}</div>'
        "<small>วันที่ ____ / ____ / ____</small></div>"
        for label in ("ผู้ชำระเงิน", "ผู้รับเงิน", "ผู้มีอำนาจลงนาม")
    )
    ref = _e(record.payment_number)
    logo = _logo()
    fonts = _fonts()
    words = _e(thai_baht(record.total_amount))
    # No live balances: the receipt must reflect this payment, not later activity.
    return f"""<!doctype html>
<html lang="th"><head><meta charset="utf-8">
<title>{ref}</title><style>{fonts}{CSS}
.summary .total-row {{ grid-template-columns: 1fr 42mm; }}
.summary .total-row.final {{ font-size: 11pt; }}
</style></head><body>
<section class="copy">
  <div class="header">
    <div>{logo}</div>
    <div class="company"><strong>{_e(name)}</strong>{company_text}</div>
    <div class="doc-heading">{TITLE}<small>เลขที่ {ref}</small></div>
  </div>
  {warning}
  <div class="info"><div>{left}</div><div>{right}</div></div>
  <table class="items">
    <colgroup><col style="width:9%"><col style="width:44%">
      <col style="width:21%"><col style="width:26%"></colgroup>
    <thead><tr><th colspan="4" class="repeat">{TITLE} · {ref}{state}</th></tr>
      <tr><th>ลำดับ</th><th>เลขที่ใบส่งของ</th><th>วันที่ใบส่งของ</th>
      <th>ยอดรับชำระ (บาท)</th></tr></thead>
    <tbody>{"".join(rows)}</tbody>
  </table>
  {long_note}
  <div class="summary">
    <div class="notes"><div class="notes-text">หมายเหตุ: {notes}</div>
      <div class="words">({words}){state}</div></div>
    <div class="totals">{totals}</div>
  </div>
  <div class="signatures">{signatures}</div>
  <div class="continuity">{TITLE} · {ref}{state} · THB</div>
</section></body></html>"""


def render_payment_pdf(
    record: "PaymentFullRead",
    *,
    executable_path: str | None = None,
) -> bytes:
    from playwright.sync_api import Error, sync_playwright

    html = build_payment_html(record)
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
            "Unable to generate payment PDF. Check Playwright Chromium installation."
        ) from exc
    finally:
        PDF_SLOTS.release()
