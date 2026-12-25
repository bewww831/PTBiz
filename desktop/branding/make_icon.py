"""Convert the company's existing logo to a multi-resolution Windows ICO."""
from pathlib import Path
import argparse

from PIL import Image, ImageOps

SIZES = (16, 24, 32, 48, 64, 128, 256)


def make_icon(source: Path, destination: Path) -> None:
    if source.resolve() == destination.resolve():
        raise ValueError("Source must not be overwritten.")
    if source.stat().st_size > 5 * 1024 * 1024:
        raise ValueError("Logo must be 5 MB or smaller.")
    with Image.open(source) as image:
        if image.format != "PNG":
            raise ValueError("Expected the original company logo as PNG.")
        if image.width * image.height > 16_000_000:
            raise ValueError("Logo dimensions are too large.")
        logo = ImageOps.exif_transpose(image).convert("RGBA")
    bounds = logo.getbbox(alpha_only=True)
    if not bounds:
        raise ValueError("The logo is fully transparent.")
    logo = logo.crop(bounds)
    # Do not distort or crop the visible logo. Leave a little breathing room.
    logo = ImageOps.contain(logo, (232, 232), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (256, 256))
    canvas.alpha_composite(logo, ((256-logo.width)//2, (256-logo.height)//2))
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp = destination.with_suffix(".tmp")
    try:
        canvas.save(temp, format="ICO", sizes=[(s, s) for s in SIZES])
        with Image.open(temp) as icon:
            if icon.ico.sizes() != {(s, s) for s in SIZES}:
                raise ValueError("ICO size verification failed.")
        temp.replace(destination)
    finally:
        temp.unlink(missing_ok=True)


if __name__ == "__main__":
    base = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser()
    parser.add_argument("--logo", type=Path,
        default=base.parent.parent / "backend/app/assets/company-logo.png")
    args = parser.parse_args()
    out = base / "ptbiz.ico"
    make_icon(args.logo, out)
    print(f"Created {out}")
