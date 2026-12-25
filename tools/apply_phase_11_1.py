"""Apply narrowly scoped changes to existing PTBiz modules, with preflight."""

import argparse
import shutil
from datetime import datetime
from pathlib import Path


def replace_once(text, old, new, name):
    if text.count(old) != 1:
        raise RuntimeError(f"{name}: expected one unchanged anchor. No files patched.")
    return text.replace(old, new, 1)


def plan(repo):
    changes = {}
    core = repo / "backend/app/core/company_identity.py"
    s = core.read_text(encoding="utf-8-sig")
    s = replace_once(
        s,
        "from pydantic import BaseModel, ConfigDict, Field, ValidationError",
        "from pydantic import BaseModel, ConfigDict, Field, ValidationError\n\n"
        "from app.core.invoice_print_settings import InvoicePrintSettings",
        core,
    )
    s = replace_once(
        s,
        "    fax: str | None = Field(default=None, max_length=50)",
        "    fax: str | None = Field(default=None, max_length=50)\n"
        "    invoice_print: InvoicePrintSettings | None = None",
        core,
    )
    changes[core] = s
    pdf = repo / "backend/app/services/invoice_pdf.py"
    s = pdf.read_text(encoding="utf-8-sig")
    s = replace_once(
        s,
        "from typing import TYPE_CHECKING, Literal",
        "from typing import TYPE_CHECKING, Literal\n\n"
        "from app.core.invoice_print_settings import invoice_print_settings",
        pdf,
    )
    s = replace_once(
        s,
        "    company = invoice.company_snapshot\n"
        "    customer = invoice.customer_snapshot",
        "    company = invoice.company_snapshot\n"
        "    print_settings = invoice_print_settings(company)\n"
        "    title = _e(title)\n    customer = invoice.customer_snapshot",
        pdf,
    )
    s = replace_once(
        s,
        'f\'<div class="signature"><div class="line">{label}</div>\'',
        'f\'<div class="signature"><div class="line">{_e(label)}</div>\'',
        pdf,
    )
    s = replace_once(
        s,
        'for label in ("ผู้รับสินค้า", "ผู้ส่งสินค้า", "ผู้มีอำนาจลงนาม")',
        "for label in (print_settings.receiver, print_settings.delivery_person, "
        "print_settings.authorized)",
        pdf,
    )
    s = replace_once(
        s,
        '    titles = COPY_TITLES.values() if copy == "all" else (COPY_TITLES[copy],)',
        """    settings = invoice_print_settings(invoice.company_snapshot)
    keys = settings.enabled_copies if copy == "all" else [copy]
    titles = [getattr(settings, key) for key in keys]""",
        pdf,
    )
    changes[pdf] = s
    action = repo / "frontend/src/features/invoices/InvoicePdfActions.tsx"
    s = action.read_text(encoding="utf-8-sig")
    s = replace_once(
        s,
        '<option value="all">All three copies</option>',
        '<option value="all">Saved copy set</option>',
        action,
    )
    s = replace_once(
        s,
        '<option value="delivery">ใบส่งของ</option>',
        '<option value="delivery">Delivery copy</option>',
        action,
    )
    s = replace_once(
        s,
        '<option value="reserve">ใบส่งของ(สำรอง)</option>',
        '<option value="reserve">Reserve copy</option>',
        action,
    )
    s = replace_once(
        s,
        '<option value="accounting">ใบบัญชี</option>',
        '<option value="accounting">Accounting copy</option>',
        action,
    )
    changes[action] = s
    return changes


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    repo = args.repo.resolve()
    changes = plan(repo)
    for path in changes:
        print(path)
    if not args.apply:
        print("Preflight passed. Use --apply to patch these three files.")
        return
    backup = (
        Path.home()
        / "PTBiz-code-backups"
        / ("phase111-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    )
    for path in changes:
        dest = backup / path.relative_to(repo)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dest)
    # All matching and backup operations happen before the first write.
    try:
        for path, text in changes.items():
            path.write_text(text, encoding="utf-8")
    except BaseException:
        for path in changes:
            shutil.copy2(backup / path.relative_to(repo), path)
        raise
    print("Patched existing files. Backup:", backup)


if __name__ == "__main__":
    main()
