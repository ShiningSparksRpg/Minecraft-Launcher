import unittest
from unittest.mock import patch
from features import recommend_graphics_preset


class GraphicsRecommendationTests(unittest.TestCase):
    def test_low_memory_recommends_fps(self):
        self.assertEqual(recommend_graphics_preset(4, 8, 4 * 1024**3), "fps")

    def test_low_cpu_recommends_fps(self):
        self.assertEqual(recommend_graphics_preset(16, 4, 8 * 1024**3), "fps")

    def test_weak_gpu_recommends_fps(self):
        self.assertEqual(recommend_graphics_preset(16, 8, 1 * 1024**3), "fps")

    def test_high_end_hardware_recommends_fancy(self):
        self.assertEqual(recommend_graphics_preset(32, 16, 8 * 1024**3), "fancy")

    def test_midrange_defaults_to_safe_fps(self):
        self.assertEqual(recommend_graphics_preset(12, 8, 3 * 1024**3), "fps")

    def test_invalid_hardware_data_fails_safe(self):
        self.assertEqual(recommend_graphics_preset("unknown", 8), "fps")


if __name__ == "__main__":
    unittest.main()
