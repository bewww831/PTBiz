"""A4 internal return documents using the original invoice snapshots."""

from typing import TYPE_CHECKING

from app.services.invoice_pdf import (
    CSS,
    FILL_ROWS,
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
    from app.schemas.sales import InvoiceFullRead
    from app.schemas.sales_return import SalesReturnFullRead

TITLE = "ใบรับคืนสินค้า"


def build_return_html(
    record: "SalesReturnFullRead",
    invoice: "InvoiceFullRead",
) -> str:
    if record.invoice_id != invoice.id:
        raise ValueError("Return and invoice do not match")
    company = invoice.company_snapshot
    customer = invoice.customer_snapshot
    salesman = invoice.salesman_snapshot or {}
    company_name = company.get("name_th") or company.get("name")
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
            _field("ลูกค้า", customer.get("name") or record.customer_name, True),
            _field("ที่อยู่", customer.get("billing_address")),
            _field("โทร.", customer.get("phone")),
            _field("เลขผู้เสียภาษี", customer.get("tax_id")),
            _field("สาขา", customer.get("branch_code")),
        ]
    )
    right = "".join(
        [
            _field("เลขที่", record.return_number, True),
            _field("วันที่รับคืน", _date(record.return_date)),
            _field("อ้างอิงใบส่งของ", record.invoice_number),
            _field("วันที่ใบส่งของ", _date(invoice.invoice_date)),
            _field("พนักงานขาย", salesman.get("name")),
            _field("เขตการขาย", salesman.get("region")),
        ]
    )
    rows = []
    for item in record.items:
        code = f'<div class="code">{_e(item.item_code)}</div>' if item.item_code else ""
        rows.append(
            "<tr>"
            f'<td class="serial">{item.line_number}</td>'
            f'<td class="desc">{code}{_e(item.item_name)}</td>'
            f'<td class="num">{item.quantity:,}</td>'
            f'<td class="unit">{_e(item.unit_name)}</td>'
            f'<td class="num">{_money(item.unit_price, 4)}</td>'
            f'<td class="num">{_money(item.line_subtotal)}</td>'
            "</tr>"
        )
    filler = '<tr class="filler">' + "<td></td>" * 6 + "</tr>"
    totals = "".join(
        [
            _total("รวมเป็นเงิน", record.subtotal),
            _total("หักส่วนลดเดิม", record.discount_amount),
            _total("ยอดหลังหักส่วนลด", record.subtotal - record.discount_amount),
            _total("ภาษีมูลค่าเพิ่ม", record.tax_amount),
            _total("ยอดรับคืนทั้งสิ้น", record.total_amount, True),
        ]
    )
    cancelled = record.status == "cancelled"
    cancel_text = " · ยกเลิก" if cancelled else ""
    warning = (
        '<div class="cancelled">เอกสารยกเลิก - ไม่มียอดรับคืนที่มีผล</div>'
        f'<div class="long-note">เหตุผลการยกเลิก: '
        f"{_e(record.cancellation_reason)}</div>"
        if cancelled
        else ""
    )
    reason = f"<strong>เหตุผลการรับคืน</strong>\n{_e(record.reason)}"
    if record.notes:
        reason += f"\n<strong>หมายเหตุ</strong>\n{_e(record.notes)}"
    long_note = ""
    if len(record.reason) + len(record.notes or "") > 350:
        long_note = f'<div class="long-note">{reason}</div>'
        reason = "ดูเหตุผลและหมายเหตุด้านบน"
    signatures = "".join(
        f'<div class="signature"><div class="line">{label}</div>'
        "<small>วันที่ ____ / ____ / ____</small></div>"
        for label in ("ผู้ส่งคืนสินค้า", "ผู้รับคืนสินค้า", "ผู้มีอำนาจลงนาม")
    )
    ref = _e(record.return_number)
    logo = _logo()
    fonts = _fonts()
    words = _e(thai_baht(record.total_amount))
    return f"""<!doctype html>
<html lang="th"><head><meta charset="utf-8">
<title>{ref}</title><style>{fonts}{CSS}</style></head><body>
<section class="copy">
  <div class="header">
    <div>{logo}</div>
    <div class="company"><strong>{_e(company_name)}</strong>{company_text}</div>
    <div class="doc-heading">{TITLE}<small>เลขที่ {ref}</small></div>
  </div>
  {warning}
  <div class="info"><div>{left}</div><div>{right}</div></div>
  <table class="items">
    <colgroup><col style="width:8%"><col style="width:39%">
      <col style="width:10%"><col style="width:10%">
      <col style="width:15%"><col style="width:18%"></colgroup>
    <thead><tr><th colspan="6" class="repeat">
      {TITLE} · {ref} · {_e(record.invoice_number)}{cancel_text}
      </th></tr>
      <tr><th>ลำดับ</th><th>รหัสสินค้า / รายละเอียด</th><th>จำนวน</th>
      <th>หน่วย</th><th>หน่วยละ</th><th>จำนวนเงิน</th></tr></thead>
    <tbody>{"".join(rows)}{filler}</tbody>
  </table>
  {long_note}
  <div class="summary">
    <div class="notes"><div class="notes-text">{reason}</div>
      <div class="words">({words})</div></div>
    <div class="totals">{totals}</div>
  </div>
  <div class="signatures">{signatures}</div>
  <div class="continuity">{TITLE} · {ref}{cancel_text} · THB</div>
</section></body></html>"""


def render_return_pdf(
    record: "SalesReturnFullRead",
    invoice: "InvoiceFullRead",
    *,
    executable_path: str | None = None,
) -> bytes:
    from playwright.sync_api import Error, sync_playwright

    html = build_return_html(record, invoice)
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
                if page.locator(".logo").count() and not page.locator(
                    ".logo"
                ).first.evaluate("(img) => img.complete && img.naturalWidth > 0"):
                    raise ValueError("Unable to decode company-logo.png")
                page.evaluate(FILL_ROWS)
                return page.pdf(
                    format="A4", print_background=True, prefer_css_page_size=True
                )
            finally:
                browser.close()
    except Error as exc:
        raise PdfUnavailable(
            "Unable to generate return PDF. Check Playwright Chromium installation."
        ) from exc
    finally:
        PDF_SLOTS.release()
