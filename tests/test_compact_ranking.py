import unittest
from PIL import Image
from ranking_service import compose_ranking_artwork

class CompactRankingTests(unittest.TestCase):
    def test_logo_is_overlaid_without_changing_original_images(self):
        logo=Image.new("RGBA",(96,96),(20,230,60,255))
        banner=Image.new("RGBA",(640,200),(210,30,40,255))
        result=compose_ranking_artwork(logo,banner)
        self.assertEqual(result.size,(640,136))
        self.assertEqual(result.getpixel((72,68)),(20,230,60))
        self.assertEqual(result.getpixel((400,68)),(210,30,40))
        self.assertEqual(banner.size,(640,200))
        self.assertEqual(logo.size,(96,96))
    def test_missing_images_still_have_visible_art(self):
        result=compose_ranking_artwork(None,None)
        self.assertEqual(result.size,(640,136))
        self.assertNotEqual(result.getpixel((72,68)),result.getpixel((400,68)))
    def test_transparent_logo_gets_readable_background(self):
        result=compose_ranking_artwork(Image.new("RGBA",(96,96),(0,0,0,0)),None)
        self.assertEqual(result.getpixel((72,68)),(255,255,255))

if __name__=="__main__":unittest.main()
