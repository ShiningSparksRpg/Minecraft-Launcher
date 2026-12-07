import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock, MagicMock
import requests
from sparky_api import fetch_public_catalog, configured_catalog_url
import ranking_service

class RankingTests(unittest.TestCase):
    def test_order_and_points(self):
        rows = [{'id':2,'name':'First','host':'a.example','rating_points':'4','logo':'/uploads/servers/a.webp'}, {'id':3,'name':'Second','host':'b.example','rating_points':'3','logo':'https://evil.example/a.png'}]
        response=Mock(status_code=200,headers={'Content-Type':'application/json'})
        response.iter_content.return_value=[json.dumps({'success':True,'servers':rows}).encode()]
        session=MagicMock(); session.get.return_value.__enter__.return_value=response
        result=fetch_public_catalog(configured_catalog_url(),session)
        self.assertEqual([(r['rank'],r['rating_points']) for r in result],[(1,4),(2,3)])
        self.assertEqual(result[0]['logo'],'https://sparky-project.online/uploads/servers/a.webp')
        self.assertIsNone(result[1]['logo'])
    def test_cache(self):
        with tempfile.TemporaryDirectory() as d, patch.object(ranking_service,'CACHE',Path(d)/'cache.json'), patch.object(ranking_service,'fetch_public_catalog') as fetch:
            fetch.return_value=[{'rank':1}]
            self.assertEqual(ranking_service.load_ranking()[0],[{'rank':1}])
            fetch.side_effect=requests.ConnectionError()
            self.assertEqual(ranking_service.load_ranking()[0],[{'rank':1}])
    def test_external_logo(self):
        with patch.object(ranking_service.requests,'get') as get:
            self.assertIsNone(ranking_service.load_logo('https://evil.example/a.png'))
            get.assert_not_called()
