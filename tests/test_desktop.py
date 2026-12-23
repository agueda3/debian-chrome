"""Exercise the real SVG loader without starting a desktop or an X server."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

try:
    from src import desktop
except (ImportError, ValueError):
    desktop = None


@unittest.skipIf(desktop is None, "Requires GTK 3 and PyGObject")
class WallpaperTests(unittest.TestCase):
    def test_cover_keeps_center_and_fills_all_four_edges(self):
        with TemporaryDirectory() as tmp, patch.object(desktop, "BACKGROUNDS", Path(tmp)):
            (Path(tmp) / "1920x1080.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="1920" height="1080" '
                'viewBox="0 0 1920 1080">'
                '<rect width="1920" height="1080" fill="#245678"/>'
                '<circle cx="960" cy="540" r="40" fill="#ff9900"/></svg>',
                encoding="utf-8")
            for width, height in [(1920, 953), (1280, 800), (390, 844), (960, 540)]:
                with self.subTest(width=width, height=height):
                    image = desktop.background(width, height)
                    self.assertEqual((image.get_width(), image.get_height()), (width, height))
                    data = image.get_pixels()
                    stride = image.get_rowstride()
                    channels = image.get_n_channels()

                    def pixel(x, y):
                        index = y * stride + x * channels
                        return data[index:index + channels]

                    self.assertEqual(pixel(width // 2, height // 2), b"\xff\x99\x00\xff"[:channels])
                    for x in (0, width - 1):
                        for y in (0, height - 1):
                            self.assertEqual(pixel(x, y), b"\x24\x56\x78\xff"[:channels])
