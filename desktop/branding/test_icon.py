from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from PIL import Image
from make_icon import make_icon, SIZES


class IconTests(unittest.TestCase):
    def test_multisize_and_logo_preserved(self):
        with TemporaryDirectory() as tmp:
            src = Path(tmp) / "logo.png"
            dst = Path(tmp) / "icon.ico"
            Image.new("RGBA", (400, 100), (30, 80, 150, 255)).save(src)
            before = src.read_bytes()
            make_icon(src, dst)
            self.assertEqual(src.read_bytes(), before)
            with Image.open(dst) as im:
                self.assertEqual(im.ico.sizes(), {(s, s) for s in SIZES})
                self.assertEqual(im.convert("RGBA").getbbox(), (12, 99, 244, 157))

    def test_blank_rejected(self):
        with TemporaryDirectory() as tmp:
            src = Path(tmp) / "logo.png"
            dst = Path(tmp) / "icon.ico"
            Image.new("RGBA", (100, 100)).save(src)
            with self.assertRaises(ValueError):
                make_icon(src, dst)
            self.assertFalse(dst.exists())


if __name__ == "__main__":
    unittest.main()
