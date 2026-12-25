"""Generate Thai A4 invoice copies from immutable invoice data."""

from base64 import b64encode
from decimal import Decimal
from html import escape
from pathlib import Path
from threading import BoundedSemaphore
from typing import TYPE_CHECKING, Literal

from app.core.invoice_logo_snapshot import saved_logo_html
from app.core.invoice_print_settings import invoice_print_settings

if TYPE_CHECKING:
    from app.schemas.sales import InvoiceFullRead

CopyKind = Literal["all", "delivery", "reserve", "accounting"]
COPY_TITLES = {
    "delivery": "ใบส่งของ",
    "reserve": "ใบส่งของ(สำรอง)",
    "accounting": "ใบบัญชี",
}
ASSETS = Path(__file__).resolve().parents[1] / "assets"
PDF_SLOTS = BoundedSemaphore(2)
DIGITS = ("", "หนึ่ง", "สอง", "สาม", "สี่", "ห้า", "หก", "เจ็ด", "แปด", "เก้า")
PLACES = ("", "สิบ", "ร้อย", "พัน", "หมื่น", "แสน")


class PdfUnavailable(RuntimeError):
    """PDF renderer unavailable or busy."""


def _integer_thai(number: int, preceded: bool = False) -> str:
    if number >= 1_000_000:
        high, low = divmod(number, 1_000_000)
        return (
            _integer_thai(high, preceded)
            + "ล้าน"
            + (_integer_thai(low, True) if low else "")
        )
    result = []
    for index, char in enumerate(str(number)):
        digit = int(char)
        place = len(str(number)) - index - 1
        if not digit:
            continue
        if place == 1 and digit in (1, 2):
            result.append("สิบ" if digit == 1 else "ยี่สิบ")
        elif place == 0 and digit == 1 and (number > 1 or preceded):
            result.append("เอ็ด")
        else:
            result.append(DIGITS[digit] + PLACES[place])
    return "".join(result)


def thai_baht(amount: Decimal) -> str:
    if not amount.is_finite() or amount < 0:
        raise ValueError("Amount must be finite and non-negative")
    cents = amount * 100
    if cents != cents.to_integral_value():
        raise ValueError("Invoice total must be accurate to satang")
    baht, satang = divmod(int(cents), 100)
    if not baht and satang:
        return _integer_thai(satang) + "สตางค์"
    main = (_integer_thai(baht) or "ศูนย์") + "บาท"
    return main + (_integer_thai(satang) + "สตางค์" if satang else "ถ้วน")


def _e(value: object) -> str:
    return escape(str(value), quote=True) if value is not None else ""


def _money(amount: Decimal, precision: int = 2) -> str:
    # Preserve up to four fractional digits for unit prices.
    formatted = f"{amount:,.{precision}f}"
    if precision > 2:
        whole, fraction = formatted.split(".")
        return whole + "." + fraction.rstrip("0").ljust(2, "0")
    return formatted


def _rate(amount: Decimal) -> str:
    result = format(amount, "f")
    return result.rstrip("0").rstrip(".") if "." in result else result


def _date(value) -> str:
    return value.strftime("%d/%m/") + str(value.year + 543)


def _image_data(path: Path, media: str) -> str:
    return f"data:{media};base64,{b64encode(path.read_bytes()).decode('ascii')}"


def _logo() -> str:
    path = ASSETS / "company-logo.png"
    if not path.is_file():
        return ""
    if path.stat().st_size > 5 * 1024 * 1024:
        raise ValueError("company-logo.png must be 5 MB or smaller")
    raw = path.read_bytes()
    if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("company-logo.png must be a valid PNG file")
    data = b64encode(raw).decode("ascii")
    return f'<img class="logo" src="data:image/png;base64,{data}" alt="">'


def _fonts() -> str:
    rules = []
    for family, stem in (
        ("PTThai", "NotoLoopedThai"),
        ("PTLatin", "NotoSans"),
    ):
        for weight, suffix in ((400, "Regular"), (700, "Bold")):
            src = _image_data(ASSETS / "fonts" / f"{stem}-{suffix}.ttf", "font/ttf")
            rules.append(
                f"@font-face{{font-family:{family};font-weight:{weight};"
                f"src:url('{src}') format('truetype');font-display:block;}}"
            )
    return "".join(rules)


CSS = """
@page { size: A4 portrait; margin: 10mm; }
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; }
body {
  width: 190mm; font-family: PTThai, PTLatin, sans-serif;
  font-size: 10pt; color: #171717; line-height: 1.36;
  -webkit-print-color-adjust: exact; print-color-adjust: exact;
}
.copy { width: 100%; }
.copy + .copy { break-before: page; }
.header { display: grid; grid-template-columns: 27mm 1fr 62mm;
  gap: 4mm; align-items: center; margin-bottom: 3mm; break-inside: avoid; }
.logo { display: block; width: 27mm; height: 24mm; object-fit: contain; }
.company { overflow-wrap: anywhere; white-space: pre-wrap; font-size: 9pt; }
.company strong { font-size: 12pt; display: block; }
.doc-heading { text-align: center; font-weight: 700; font-size: 17pt;
  background: #e8ebef; border-radius: 3mm; padding: 2.5mm 1mm;
  overflow-wrap: anywhere; }
.doc-heading small { font-size: 9pt; display: block; font-weight: 400; }
.info { display: grid; grid-template-columns: 53% 47%;
  border: 0.3mm solid #757575; border-radius: 2mm;
  margin-bottom: 2mm; break-inside: avoid; }
.info > div { padding: 2.5mm; min-width: 0; }
.info > div + div { border-left: 0.25mm solid #888; }
.field { display: grid; grid-template-columns: 27mm 1fr;
  gap: 1.5mm; margin-bottom: 1mm; }
.field:last-child { margin-bottom: 0; }
.field span { color: #474747; font-size: 9pt; }
.field strong { font-weight: 400; overflow-wrap: anywhere; white-space: pre-wrap; }
.field.bold strong { font-weight: 700; }
.items { border-collapse: collapse; table-layout: fixed; width: 100%; }
.items th, .items td { border: 0.25mm solid #888; padding: 1.6mm 1.4mm;
  vertical-align: top; overflow-wrap: anywhere; }
.items th { font-weight: 700; text-align: center; background: #e8ebef; }
.items thead { display: table-header-group; }
.items tr { break-inside: avoid; }
.items .serial { text-align: center; }
.items .num { text-align: right; font-variant-numeric: tabular-nums; }
.items .unit { text-align: center; }
.items .desc { white-space: pre-wrap; }
.items .code { font-size: 8.5pt; color: #505050; }
.items .repeat { text-align: left; padding: 1mm 2mm;
  font-size: 8.5pt; background: white; }
.items .filler { display: none; }
.items .filler td { padding: 0; border-top: 0; }
.summary { display: grid; grid-template-columns: 53% 47%;
  border: 0.25mm solid #888; border-top: 0; break-inside: avoid; }
.notes { padding: 2.5mm; overflow-wrap: anywhere; white-space: pre-wrap;
  display: flex; flex-direction: column; justify-content: space-between; }
.notes-text { min-height: 17mm; }
.long-note { border: 0.25mm solid #888; padding: 2mm; margin: 1mm 0;
  white-space: pre-wrap; overflow-wrap: anywhere; }
.words { margin: 3mm -2.5mm -2.5mm; padding: 2mm;
  text-align: center; background: #e8ebef; border-top: 0.25mm solid #888;
  font-weight: 700; white-space: normal; }
.totals { border-left: 0.25mm solid #888; }
.total-row { display: grid; grid-template-columns: 1fr 36mm;
  gap: 2mm; padding: 1.4mm 2mm; }
.total-row span:last-child { text-align: right; overflow-wrap: anywhere; }
.total-row.final { background: #e8ebef; font-weight: 700; font-size: 12pt;
  border-top: 0.25mm solid #888; padding-block: 2.5mm; }
.signatures { display: grid; grid-template-columns: repeat(3, 1fr);
  margin-top: 2mm; border: 0.3mm solid #888; border-radius: 2mm;
  break-inside: avoid; }
.signature { min-height: 27mm; padding: 2mm 3mm; text-align: center;
  display: flex; flex-direction: column; justify-content: flex-end; }
.signature + .signature { border-left: 0.25mm solid #888; }
.signature .line { border-top: 0.25mm solid #888; padding-top: 1mm; }
.signature small { font-size: 8.5pt; margin-top: 1mm; }
.cancelled { border: 0.4mm solid #8b0000; padding: 1mm;
  text-align: center; font-weight: 700; color: #8b0000; margin-bottom: 2mm; }
.cancellation-reason { margin: 1mm 0; overflow-wrap: anywhere; }
.continuity { font-size: 8pt; color: #555; text-align: right;
  margin-top: 1mm; break-inside: avoid; }
"""


def _field(label: str, value: object, bold: bool = False) -> str:
    if value is None or value == "":
        return ""
    cls = "field bold" if bold else "field"
    return (
        f'<div class="{cls}"><span>{_e(label)}</span><strong>{_e(value)}</strong></div>'
    )


def _total(label: str, amount: Decimal, final: bool = False) -> str:
    cls = "total-row final" if final else "total-row"
    return (
        f'<div class="{cls}"><span>{_e(label)}</span>'
        f"<span>{_money(amount)}</span></div>"
    )


def _copy_html(invoice: "InvoiceFullRead", title: str, logo: str) -> str:
    company = invoice.company_snapshot
    print_settings = invoice_print_settings(company)
    title = _e(title)
    customer = invoice.customer_snapshot
    salesman = invoice.salesman_snapshot or {}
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
            _field("เลขที่", invoice.invoice_number, True),
            _field("วันที่", _date(invoice.invoice_date)),
            _field("เครดิต", f"{invoice.credit_days} วัน"),
            _field("ครบกำหนด", _date(invoice.due_date)),
            _field("พนักงานขาย", salesman.get("name")),
            _field("เขตการขาย", salesman.get("region")),
        ]
    )
    rows = []
    for item in invoice.items:
        # These are snapshots, not live product or unit lookups.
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
    discount_label = "หักส่วนลด"
    if invoice.discount_type == "percentage":
        discount_label += f" ({_rate(invoice.discount_value)}%)"
    totals = "".join(
        [
            _total("รวมเป็นเงิน", invoice.subtotal),
            _total(discount_label, invoice.discount_amount),
            _total("ยอดหลังหักส่วนลด", invoice.subtotal - invoice.discount_amount),
            _total(
                f"ภาษีมูลค่าเพิ่ม ({_rate(invoice.vat_rate)}%)"
                if invoice.vat_enabled
                else "ภาษีมูลค่าเพิ่ม (ไม่คิด)",
                invoice.tax_amount,
            ),
            _total("จำนวนเงินรวมทั้งสิ้น", invoice.total_amount, True),
        ]
    )
    cancelled = invoice.status == "cancelled"
    cancel_text = " · ยกเลิก" if cancelled else ""
    warning = (
        '<div class="cancelled">เอกสารยกเลิก</div>'
        f'<div class="cancellation-reason">{_e(invoice.cancellation_reason)}</div>'
        if cancelled
        else ""
    )
    notes = f"<strong>หมายเหตุ</strong>\n{_e(invoice.notes)}" if invoice.notes else ""
    long_note = ""
    if invoice.notes and len(invoice.notes) > 500:
        long_note = f'<div class="long-note">{notes}</div>'
        notes = "<strong>หมายเหตุ</strong> ดูข้อความด้านบน"
    signatures = "".join(
        f'<div class="signature"><div class="line">{_e(label)}</div>'
        "<small>วันที่ ____ / ____ / ____</small></div>"
        for label in (
            print_settings.receiver,
            print_settings.delivery_person,
            print_settings.authorized,
        )
    )
    ref = _e(invoice.invoice_number)
    # Repeat copy title and invoice number on the table header on continuation pages.
    return f"""
<section class="copy">
  <div class="header">
    <div>{logo}</div>
    <div class="company"><strong>{_e(name)}</strong>{company_text}</div>
    <div class="doc-heading">{title}<small>เลขที่ {ref}</small></div>
  </div>
  {warning}
  <div class="info"><div>{left}</div><div>{right}</div></div>
  <table class="items">
    <colgroup><col style="width:8%"><col style="width:39%">
      <col style="width:10%"><col style="width:10%">
      <col style="width:15%"><col style="width:18%"></colgroup>
    <thead><tr><th colspan="6" class="repeat">{title} · {ref}{cancel_text}</th></tr>
      <tr><th>ลำดับ</th><th>รหัสสินค้า / รายละเอียด</th><th>จำนวน</th>
      <th>หน่วย</th><th>หน่วยละ</th><th>จำนวนเงิน</th></tr>
    </thead>
    <tbody>{"".join(rows)}{filler}</tbody>
  </table>
  {long_note}
  <div class="summary">
    <div class="notes"><div class="notes-text">{notes}</div>
      <div class="words">({_e(thai_baht(invoice.total_amount))})</div></div>
    <div class="totals">{totals}</div>
  </div>
  <div class="signatures">{signatures}</div>
  <div class="continuity">{title} · {ref}{cancel_text} · THB</div>
</section>"""


def build_invoice_html(invoice: "InvoiceFullRead", copy: CopyKind = "all") -> str:
    if copy != "all" and copy not in COPY_TITLES:
        raise ValueError("Invalid invoice copy")
    settings = invoice_print_settings(invoice.company_snapshot)
    keys = settings.enabled_copies if copy == "all" else [copy]
    titles = [getattr(settings, key) for key in keys]
    logo = saved_logo_html(invoice.company_snapshot)
    if logo is None:
        logo = _logo()
    parts = "".join(_copy_html(invoice, title, logo) for title in titles)
    return (
        '<!doctype html><html lang="th"><head><meta charset="utf-8">'
        f"<title>{_e(invoice.invoice_number)}</title>"
        f"<style>{_fonts()}{CSS}</style></head><body>{parts}</body></html>"
    )


# For a short invoice, extend the blank table body so the total and signatures
# sit close to the bottom of A4. Long invoices paginate naturally.
FILL_ROWS = """
() => {
  const target = 274 * 96 / 25.4;
  for (const copy of document.querySelectorAll('.copy')) {
    const spare = target - copy.getBoundingClientRect().height;
    if (spare > 35) {
      const filler = copy.querySelector('.filler');
      filler.style.display = 'table-row';
      filler.style.height = Math.floor(spare - 4) + 'px';
    }
  }
}
"""


def render_invoice_pdf(
    invoice: "InvoiceFullRead",
    copy: CopyKind = "all",
    *,
    executable_path: str | None = None,
) -> bytes:
    from playwright.sync_api import Error, sync_playwright

    html = build_invoice_html(invoice, copy)
    if not PDF_SLOTS.acquire(blocking=False):
        raise PdfUnavailable("PDF generation is busy. Please try again.")
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                headless=True, executable_path=executable_path
            )
            try:
                page = browser.new_page()
                # Only self-contained document content, no web resources.
                page.route("http://**/*", lambda route: route.abort())
                page.route("https://**/*", lambda route: route.abort())
                page.emulate_media(media="print")
                page.set_content(html, wait_until="load", timeout=30000)
                page.evaluate("document.fonts.ready")
                # Prevent silent omission of a corrupted current logo.
                if page.locator(".logo").count() and not page.locator(
                    ".logo"
                ).first.evaluate("(img) => img.complete && img.naturalWidth > 0"):
                    raise ValueError("Unable to decode company-logo.png")
                page.evaluate(FILL_ROWS)
                return page.pdf(
                    format="A4",
                    print_background=True,
                    prefer_css_page_size=True,
                )
            finally:
                browser.close()
    except Error as exc:
        raise PdfUnavailable(
            "Unable to generate PDF. Check Playwright Chromium installation."
        ) from exc
    finally:
        PDF_SLOTS.release()
