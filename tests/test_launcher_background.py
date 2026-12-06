import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageChops, ImageOps

from launcher_background import (
    LEGACY_ARTWORK, WINDOWS_ARTWORK,
    load_launcher_background, render_launcher_background,
)


class LauncherBackgroundTests(unittest.TestCase):
    def setUp(self):
        workdir = tempfile.TemporaryDirectory()
        self.addCleanup(workdir.cleanup)
        self.directory = Path(workdir.name)
        self.resource = self.directory.__truediv__
        Image.new("RGB", (4, 2), "blue").save(self.resource(WINDOWS_ARTWORK))
        Image.new("RGB", (4, 2), "white").save(self.resource(LEGACY_ARTWORK))

    def test_windows_default_uses_bundled_artwork(self):
        image, branded = load_launcher_background("", self.resource, platform="win32")
        self.assertTrue(branded)
        self.assertEqual(image.getpixel((0, 0)), (0, 0, 255))

    def test_custom_path_wins_without_blur(self):
        custom = self.resource("custom.png")
        Image.new("RGB", (4, 2), "red").save(custom)
        image, branded = load_launcher_background(custom, self.resource, platform="win32")
        self.assertFalse(branded)
        self.assertEqual(image.getpixel((0, 0)), (255, 0, 0))

    def test_missing_or_corrupt_assets_fall_back_without_crashing(self):
        invalid = self.resource("corrupt.png")
        invalid.write_text("invalid image", encoding="utf-8")
        image, branded = load_launcher_background(invalid, self.resource, platform="win32")
        self.assertTrue(branded)
        self.resource(WINDOWS_ARTWORK).unlink()
        image, branded = load_launcher_background(invalid, self.resource, platform="win32")
        self.assertFalse(branded)
        self.assertEqual(image.getpixel((0, 0)), (255, 255, 255))
        self.resource(LEGACY_ARTWORK).unlink()
        self.assertEqual(load_launcher_background(invalid, self.resource, platform="win32"), (None, False))

    def test_other_platforms_keep_the_old_default(self):
        image, branded = load_launcher_background("", self.resource, platform="linux")
        self.assertFalse(branded)
        self.assertEqual(image.getpixel((0, 0)), (255, 255, 255))

    def test_render_blurs_only_branded_artwork_and_does_not_mutate_source(self):
        source = Image.new("RGB", (100, 40), "black")
        source.paste("white", (50, 0, 100, 40))
        saved = source.copy()
        size = (60, 40)
        branded = render_launcher_background(source, size, branded=True)
        self.assertEqual(branded.size, size)
        self.assertIsNotNone(ImageChops.difference(branded, ImageOps.fit(source, size)).getbbox())
        self.assertEqual(branded.getpixel((0, 0)), (0, 0, 0))
        self.assertEqual(branded.getpixel((59, 39)), (255, 255, 255))
        self.assertEqual(render_launcher_background(source, size, branded=False).size, (60, 24))
        self.assertIsNone(ImageChops.difference(source, saved).getbbox())

    def test_narrow_windows_panel_keeps_the_right_hand_mascot(self):
        source = Image.new("RGB", (160, 90), "blue")
        source.paste("white", (105, 25, 143, 75))
        branded = render_launcher_background(source, (55, 90), branded=True)
        self.assertEqual(branded.getpixel((25, 45)), (255, 255, 255))
