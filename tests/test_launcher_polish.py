import unittest
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageOps

from launcher_background import render_full_window_art
from launcher_motion import FRAME_COUNT, navigation_frame
from launcher_wallpaper import tint_surface


class LauncherPolishTests(unittest.TestCase):
    def test_nav_entrance_settles_exactly_and_eases_out(self):
        frames = [navigation_frame(frame) for frame in range(FRAME_COUNT + 1)]
        self.assertEqual(frames[0], (8, "#E5F5FF"))
        self.assertEqual(frames[-1], (0, "#C8E8FA"))
        self.assertEqual(navigation_frame(900), frames[-1])
        offsets = [offset for offset, _ in frames]
        self.assertEqual(offsets, sorted(offsets, reverse=True))
        self.assertGreater(offsets[0] - offsets[1], offsets[-2] - offsets[-1])

    def test_branded_art_centers_subject_and_custom_crop_is_unchanged(self):
        source = Image.new("RGB", (192, 108), "black")
        source.paste("#FFFFFF", (132, 52, 151, 77))
        for width, height in ((1000, 680), (1180, 760), (1920, 1080)):
            scene = render_full_window_art(source, (width, height))
            center = 204 + (width - 224) * 0.31
            self.assertEqual(scene.size, (width, height))
            self.assertGreater(scene.getpixel((round(center), round(height * .42)))[0], 200)
        size = (620, 410)
        expected = ImageOps.fit(source, size, Image.Resampling.LANCZOS).filter(
            ImageFilter.GaussianBlur(min(3.0, max(1.0, min(size) / 300))))
        self.assertIsNone(ImageChops.difference(
            render_full_window_art(source, size, branded=False), expected).getbbox())

    def test_official_logo_is_bundled_artwork_not_a_system_glyph(self):
        path = Path(__file__).resolve().parents[1]
        source = (path / 'sparky-sparkles.svg').read_text(encoding="utf-8")
        self.assertIn('fill="#72C9F5"', source)
        self.assertEqual(source.count("<path "), 3)
        with Image.open(path / 'sparky-sparkles.png') as logo:
            self.assertEqual(logo.mode, 'RGBA')
            self.assertEqual(logo.getpixel((0, 0))[3], 0)
            for point in ((47, 53), (93, 22), (93, 86)):
                x, y = point
                self.assertEqual(logo.getpixel((round(x / 120 * logo.width), round(y / 120 * logo.height))),
                    (114, 201, 245, 255))

    def test_corner_shows_wallpaper_without_removing_panel_interior(self):
        crop = Image.new("RGB", (72, 44), "#4080B0")
        rounded = tint_surface(crop, "#F3F8FC", 0.8, 15)
        plain = tint_surface(crop, "#F3F8FC", 0.8)
        backdrop = tint_surface(crop, "#EAF7FF", 0.25)
        self.assertEqual(rounded.size, crop.size)
        self.assertEqual(rounded.getpixel((0, 0)), backdrop.getpixel((0, 0)))
        self.assertEqual(rounded.getpixel((36, 22)), plain.getpixel((36, 22)))
        clipped = tint_surface(crop, "#F3F8FC", 0.8, 15, (-15, 0, 71, 43))
        self.assertEqual(clipped.getpixel((0, 10)), plain.getpixel((0, 10)))


if __name__ == "__main__":
    unittest.main()
