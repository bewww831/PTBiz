"""Collection worksheet from confirmed batch snapshots, not live receivables."""

from collections import defaultdict
from decimal import Decimal, localcontext
from io import BytesIO
from uuid import UUID

from sqlalchemy.orm import Session

from app.schemas.billing_batch import BatchDetail
from app.schemas.billing_statement import (
    BillingStatementFullRead,
    BillingStatementItemRead,
)
from app.services.billing_statement_pdf import build_billing_statement_html
from app.services.billing_statement_service import get_billing_statement
from app.services.invoice_pdf import (
    PDF_SLOTS,
    PdfUnavailable,
    _date,
    _e,
    _fonts,
    _money,
)


def collection_groups(batch: BatchDetail):
    groups = defaultdict(list)
    if len(batch.items) != batch.invoice_count or len(
        {x.invoice_id for x in batch.items}
    ) != len(batch.items):
        raise ValueError("Batch invoice counts do not reconcile")
    if not batch.items or any(x.statement_status != "issued" for x in batch.items):
        raise ValueError(
            "A linked billing statement is no longer issued. "
            "Review the batch before printing."
        )
    for item in batch.items:
        if item.outstanding_amount <= 0:
            raise ValueError("Invalid batch outstanding amount")
        groups[item.customer_id].append(item)
    with localcontext() as ctx:
        ctx.prec = 60
        rows = []
        for items in groups.values():
            latest = max(
                items,
                key=lambda x: (x.invoice_date, x.invoice_number, str(x.invoice_id)),
            )
            customer = latest.customer_snapshot
            row = (
                customer.get("name") or str(latest.customer_id),
                customer.get("billing_address") or "",
                sorted({x.invoice_date for x in items}),
                sum((x.outstanding_amount for x in items), Decimal(0)),
            )
            rows.append((row, items))
        if (
            len(rows) != batch.customer_count
            or sum((r[0][3] for r in rows), Decimal(0)) != batch.total_amount
        ):
            raise ValueError("Batch totals do not reconcile")
    return sorted(rows, key=lambda r: (r[0][0], r[0][1], str(r[1][0].customer_id)))


def collection_rows(batch: BatchDetail):
    return [row for row, _ in collection_groups(batch)]


def build_collection_html(batch: BatchDetail) -> str:
    rows = collection_rows(batch)
    owner = batch.salesman_snapshot or {"name": "บริษัท (ขายตรง)"}
    body = []
    for name, address, dates, amount in rows:
        body.append(
            f"<tr><td>{_e(name)}</td><td>{_e(address)}</td>"
            f"<td>{'<br>'.join(_date(d) for d in dates)}</td>"
            f'<td class="num">{_money(amount)}</td>' + "<td></td>" * 12 + "</tr>"
        )
    widths = [12, 13, 7, 8, 6, 6, 6, 5, 4, 6, 5, 5, 5, 5, 6, 6]
    cols = "".join(f'<col style="width:{w / sum(widths) * 100:.3f}%">' for w in widths)
    return (
        '<!doctype html><html lang="th"><head><meta charset="utf-8">'
        f"<style>{_fonts()}\n"
        "@page { size:A4 landscape; margin:8mm; @bottom-right { "
        'content: counter(page) " / " counter(pages); } }\n'
        "body { font-family:PTThai,PTLatin,sans-serif; font-size:9pt; "
        "color:#111; }\n"
        "h1 { text-align:center; font-size:16pt; margin:0 0 2mm; }\n"
        "p { margin:1mm 0; } table { border-collapse:collapse; "
        "width:100%; table-layout:fixed; }\n"
        "th,td { border:.2mm solid #333; padding:1mm; "
        "overflow-wrap:anywhere; vertical-align:top; }\n"
        "th { text-align:center; background:#eee; } td { height:12mm; "
        "} tr { break-inside:avoid; }\n"
        "thead { display:table-header-group; } .num { text-align:right;"
        " } .total { font-weight:bold; }\n"
        f"</style></head><body><table><colgroup>{cols}</colgroup><thead>\n"
        '<tr><th colspan="16"><h1>ใบรายงานการวางบิล</h1><p>โดย '
        f"{_e(owner.get('name'))} · {_e(owner.get('region'))} · "
        f"{_e(batch.batch_number)}</p><p>ช่วงใบส่งของ "
        f"{_date(batch.period_start)} – {_date(batch.period_end)} · "
        f"วันที่วางบิล {_date(batch.billing_date)}</p><p>ยอดคงเหลือ ณ "
        "เวลายืนยันชุดวางบิล (ไม่ใช่ยอดปัจจุบัน)</p></th></tr>\n"
        '<tr><th rowspan="2">ชื่อลูกค้า</th><th rowspan="2">ที่อยู่</th>'
        '<th rowspan="2">วันที่ใบส่งของ</th><th rowspan="2">จำนวนเงิน</th>'
        '<th colspan="3">การเก็บบัญชี</th><th colspan="4">'
        'รายละเอียดเช็ค</th><th rowspan="2">ส่วนลด</th><th rowspan="2">'
        'บิลคืน</th><th rowspan="2">สินค้าคืน</th><th rowspan="2">'
        'ค้างชำระ</th><th rowspan="2">หมายเหตุ</th></tr>\n'
        "<tr><th>เงินสด</th><th>เช็ค</th><th>เงินโอน</th><th>ธนาคาร</th>"
        "<th>สาขา</th><th>เลขที่เช็ค</th><th>วันที่</th></tr></thead>"
        f"<tbody>{''.join(body)}\n"
        '<tr class="total"><td colspan="3">รวมทั้งสิ้น</td><td '
        f'class="num">{_money(batch.total_amount)}</td>'
        f"{'<td></td>' * 12}</tr></tbody></table></body></html>"
    )


def render_collection_pdf(batch: BatchDetail) -> bytes:
    from playwright.sync_api import Error, sync_playwright

    html = build_collection_html(batch)
    if not PDF_SLOTS.acquire(blocking=False):
        raise PdfUnavailable("PDF generation is busy")
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            try:
                page = browser.new_page()
                page.route("http://**/*", lambda route: route.abort())
                page.route("https://**/*", lambda route: route.abort())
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
        raise PdfUnavailable("Check Playwright Chromium installation") from exc
    finally:
        PDF_SLOTS.release()


def scoped_statement(record: BillingStatementFullRead, lines, batch: BatchDetail):
    """Reuse original identity; never mutate or issue a new statement."""
    if not lines or record.status != "issued" or not record.billing_statement_number:
        raise ValueError("Linked statement is not issued")
    originals = {item.invoice_id: item for item in record.items}
    if len(originals) != len(record.items):
        raise ValueError("Duplicate invoice in original statement")
    by_invoice = {line.invoice_id: line for line in lines}
    if len(by_invoice) != len(lines) or not by_invoice.keys() <= originals.keys():
        raise ValueError("Batch contains unrelated statement invoices")
    scoped = []
    changed = len(lines) != len(originals)
    for original in sorted(record.items, key=lambda item: item.line_number):
        line = by_invoice.get(original.invoice_id)
        if line is None:
            continue
        if (
            line.customer_id != record.customer_id
            or line.billing_statement_id != record.id
            or line.billing_statement_number != record.billing_statement_number
            or line.invoice_number != original.invoice_number
            or line.invoice_date != original.invoice_date
            or line.original_amount != original.original_total_amount
        ):
            raise ValueError("Batch statement identity does not reconcile")
        amounts = {
            "original_total_amount": line.original_amount,
            "total_returned_amount": line.returned_amount,
            "total_paid_amount": line.paid_amount,
            "outstanding_amount": line.outstanding_amount,
        }
        changed |= any(getattr(original, k) != v for k, v in amounts.items())
        scoped.append(
            BillingStatementItemRead.model_validate(
                {
                    **original.model_dump(),
                    **amounts,
                    "line_number": len(scoped) + 1,
                    "current_balance": None,
                }
            )
        )
    if not changed:
        return record, None
    with localcontext() as ctx:
        ctx.prec = 60
        total = sum((item.outstanding_amount for item in scoped), Decimal(0))
    # Notes can refer to omitted invoices, so omit free text for scoped copies.
    copy = BillingStatementFullRead.model_validate(
        {
            **record.model_dump(),
            "items": scoped,
            "total_amount": total,
            "notes": None,
            "payment_instructions": None,
        }
    )
    notice = (
        f"สำเนาสำหรับชุดวางบิล {batch.batch_number} "
        f"วันที่ {_date(batch.billing_date)} — เฉพาะใบส่งของในชุดนี้ "
        "ยอด ณ เวลายืนยันชุด ไม่ใช่ใบวางบิลฉบับใหม่หรือยอดปัจจุบัน"
    )
    return copy, notice


def prepare_collection_package(db: Session, batch: BatchDetail):
    """Load all linked statements before releasing the read transaction."""
    groups = collection_groups(batch)
    # Consistent lock order, even when historical batches share statements.
    statement_ids = sorted({line.billing_statement_id for line in batch.items}, key=str)
    records = {sid: get_billing_statement(db, sid) for sid in statement_ids}
    documents = [(build_collection_html(batch), True)]
    seen: set[UUID] = set()
    for _, lines in groups:
        by_statement = defaultdict(list)
        for line in lines:
            by_statement[line.billing_statement_id].append(line)
        for sid in sorted(
            by_statement,
            key=lambda sid: (
                records[sid].billing_date,
                records[sid].billing_statement_number or "",
                str(sid),
            ),
        ):
            if sid in seen:
                raise ValueError("Statement belongs to multiple collection customers")
            seen.add(sid)
            record, notice = scoped_statement(records[sid], by_statement[sid], batch)
            documents.append(
                (build_billing_statement_html(record, batch_notice=notice), False)
            )
    return documents


def merge_collection_pdfs(parts) -> bytes:
    from pypdf import PdfReader, PdfWriter
    from pypdf.errors import PdfReadError

    writer = PdfWriter()
    try:
        for part in parts:
            reader = PdfReader(BytesIO(part))
            if not reader.pages:
                raise ValueError("Empty PDF document")
            for page in reader.pages:
                writer.add_page(page)
        if not writer.pages:
            raise ValueError("Empty collection package")
        output = BytesIO()
        writer.write(output)
        return output.getvalue()
    except PdfReadError as exc:
        raise PdfUnavailable("Unable to combine generated PDFs") from exc
    finally:
        writer.close()


def render_collection_package(
    documents, *, executable_path: str | None = None
) -> bytes:
    from playwright.sync_api import Error, sync_playwright

    if not PDF_SLOTS.acquire(blocking=False):
        raise PdfUnavailable("PDF generation is busy")
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                headless=True, executable_path=executable_path
            )
            try:

                def parts():
                    page = browser.new_page()
                    try:
                        page.route("http://**/*", lambda route: route.abort())
                        page.route("https://**/*", lambda route: route.abort())
                        page.emulate_media(media="print")
                        for html, landscape in documents:
                            page.set_content(html, wait_until="load", timeout=30000)
                            page.evaluate("document.fonts.ready")
                            logo = page.locator(".logo")
                            if logo.count() and not logo.first.evaluate(
                                "(img) => img.complete && img.naturalWidth > 0"
                            ):
                                raise ValueError("Unable to decode company-logo.png")
                            yield page.pdf(
                                format="A4",
                                landscape=landscape,
                                print_background=True,
                                prefer_css_page_size=True,
                            )
                    finally:
                        page.close()

                return merge_collection_pdfs(parts())
            finally:
                browser.close()
    except (Error, ImportError) as exc:
        raise PdfUnavailable(
            "Check Playwright Chromium and pypdf installation"
        ) from exc
    finally:
        PDF_SLOTS.release()
