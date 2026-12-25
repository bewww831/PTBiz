"""Capture a small self-contained PNG in the immutable invoice snapshot."""

from base64 import b64decode, b64encode
from binascii import Error as Base64Error
from io import BytesIO

from PIL import Image, UnidentifiedImageError

from app.core import company_identity

KEY = "invoice_logo_png"
MAX_SOURCE_BYTES = 5 * 1024 * 1024
MAX_SNAPSHOT_BYTES = 128 * 1024
MAX_SNAPSHOT_ENCODED = 4 * ((MAX_SNAPSHOT_BYTES + 2) // 3)
MAX_SOURCE_SIDE = 2000
PRINT_SIDE = 320
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def _png_bytes(image: Image.Image) -> bytes:
    out = BytesIO()
    image.save(out, format="PNG", optimize=True)
    return out.getvalue()


def _normalize(raw: bytes) -> bytes:
    if len(raw) > MAX_SOURCE_BYTES or not raw.startswith(PNG_SIGNATURE):
        raise ValueError("Company logo must be a PNG of at most 5 MB.")
    try:
        with Image.open(BytesIO(raw)) as image:
            if (
                image.format != "PNG"
                or not 1 <= image.width <= MAX_SOURCE_SIDE
                or not 1 <= image.height <= MAX_SOURCE_SIDE
                or getattr(image, "n_frames", 1) != 1
            ):
                raise ValueError(
                    "Company logo must be a single PNG, at most 2000 x 2000."
                )
            image.load()
            rendered = image.convert("RGBA")
            rendered.thumbnail((PRINT_SIDE, PRINT_SIDE), Image.Resampling.LANCZOS)
            # Do not persist metadata from the uploaded file.
            rendered.info.clear()
            result = _png_bytes(rendered)
            if len(result) > MAX_SNAPSHOT_BYTES:
                # The print box is only 27 x 24 mm. Limit large photo-like logos
                # to a compact RGBA palette while retaining transparency.
                compact = rendered.quantize(
                    colors=256, method=Image.Quantize.FASTOCTREE
                )
                compact.info.clear()
                result = _png_bytes(compact)
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as exc:
        raise ValueError("Company logo is invalid. Upload a replacement.") from exc
    if len(result) > MAX_SNAPSHOT_BYTES:
        raise ValueError("Company logo exceeds the invoice snapshot size limit.")
    return result


def capture_invoice_logo(company: dict) -> dict:
    """Return a new dict; missing image is explicitly frozen as no logo.

    A bad or unreadable configured logo fails issuance rather than silently
    saving the wrong image. The issuer's existing transaction rolls back.
    """
    path = company_identity.COMPANY_FILE.with_name("company-logo.png")
    try:
        with path.open("rb") as stream:
            raw = stream.read(MAX_SOURCE_BYTES + 1)
    except FileNotFoundError:
        return {**company, KEY: None}
    except OSError as exc:
        raise ValueError(
            "Unable to read company logo. Check company settings."
        ) from exc
    encoded = b64encode(_normalize(raw)).decode("ascii")
    return {**company, KEY: encoded}


def saved_logo_html(snapshot: dict) -> str | None:
    """None indicates a legacy invoice; '' indicates intentionally no logo."""
    if KEY not in snapshot:
        return None
    saved = snapshot[KEY]
    if saved is None:
        return ""
    if not isinstance(saved, str) or not 1 <= len(saved) <= MAX_SNAPSHOT_ENCODED:
        raise ValueError("Invalid historical invoice logo.")
    try:
        raw = b64decode(saved, validate=True)
        if len(raw) > MAX_SNAPSHOT_BYTES or not raw.startswith(PNG_SIGNATURE):
            raise ValueError("Invalid historical invoice logo.")
        with Image.open(BytesIO(raw)) as image:
            if (
                image.format != "PNG"
                or not 1 <= image.width <= PRINT_SIDE
                or not 1 <= image.height <= PRINT_SIDE
                or getattr(image, "n_frames", 1) != 1
            ):
                raise ValueError("Invalid historical invoice logo.")
            image.load()
    except (
        Base64Error,
        UnidentifiedImageError,
        Image.DecompressionBombError,
        OSError,
    ) as exc:
        raise ValueError("Invalid historical invoice logo.") from exc
    canonical = b64encode(raw).decode("ascii")
    return f'<img class="logo" src="data:image/png;base64,{canonical}" alt="">'
