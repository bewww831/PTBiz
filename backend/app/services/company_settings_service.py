"""Local-only settings storage; atomic replacement and optimistic revision."""

import base64
import binascii
import hashlib
import os
import tempfile
from io import BytesIO
from pathlib import Path
from threading import RLock

from PIL import Image, UnidentifiedImageError

from app.core.company_identity import COMPANY_FILE, CompanyIdentity
from app.core.invoice_print_settings import InvoicePrintSettings

LOGO_FILE = COMPANY_FILE.with_name("company-logo.png")
MAX_LOGO = 5 * 1024 * 1024
MAX_ENCODED = 4 * ((MAX_LOGO + 2) // 3)
LOCK = RLock()


def _revision(data: bytes | None) -> str:
    return hashlib.sha256(data).hexdigest() if data is not None else "missing"


def _read_company():
    try:
        raw = COMPANY_FILE.read_bytes()
    except FileNotFoundError:
        return None, "missing"
    return CompanyIdentity.model_validate_json(raw.decode("utf-8-sig")), _revision(raw)


def get_settings():
    with LOCK:
        company, revision = _read_company()
        if company is None:
            result = None
        else:
            result = company.model_dump(mode="json")
            result["invoice_print"] = (
                company.invoice_print or InvoicePrintSettings()
            ).model_dump(mode="json")
        return {
            "company": result,
            "revision": revision,
            "logo_exists": LOGO_FILE.is_file(),
        }


def _replace(path: Path, content: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".ptbiz-settings-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def save_company(company: CompanyIdentity, expected_revision: str):
    with LOCK:
        _, revision = _read_company()
        if revision != expected_revision:
            raise ValueError("Company settings changed. Reload before saving.")
        _replace(COMPANY_FILE, company.model_dump_json(indent=2).encode("utf-8"))
        return get_settings()


def normalize_logo(encoded: str) -> bytes:
    if len(encoded) > MAX_ENCODED:
        raise ValueError("Logo must be 5 MB or smaller")
    try:
        content = base64.b64decode(encoded, validate=True)
        if not content or len(content) > MAX_LOGO:
            raise ValueError("Logo must be 5 MB or smaller")
        with Image.open(BytesIO(content)) as image:
            if image.format not in {"PNG", "JPEG"}:
                raise ValueError("Select a PNG or JPEG image")
            if (
                image.width < 1
                or image.height < 1
                or image.width > 2000
                or image.height > 2000
            ):
                raise ValueError("Logo dimensions must be at most 2000 × 2000")
            if getattr(image, "n_frames", 1) != 1:
                raise ValueError("Animated logos are not supported")
            image.load()
            stream = BytesIO()
            image.convert("RGBA").save(stream, format="PNG", optimize=True)
            result = stream.getvalue()
        if len(result) > MAX_LOGO:
            raise ValueError("Converted logo is too large")
        return result
    except (
        binascii.Error,
        UnidentifiedImageError,
        Image.DecompressionBombError,
        OSError,
    ) as exc:
        raise ValueError("Invalid image data") from exc


def save_logo(encoded: str):
    content = normalize_logo(encoded)
    with LOCK:
        _read_company()
        _replace(LOGO_FILE, content)
        return get_settings()


def read_logo() -> bytes | None:
    with LOCK:
        try:
            raw = LOGO_FILE.read_bytes()
        except FileNotFoundError:
            return None
        if len(raw) > MAX_LOGO or not raw.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("Existing company logo is invalid")
        return raw


def remove_logo():
    with LOCK:
        _read_company()
        LOGO_FILE.unlink(missing_ok=True)
        return get_settings()
