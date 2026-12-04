import unittest
from pathlib import Path
from urllib.request import build_opener, ProxyHandler
import json
from social_api.local_service import LocalFriendsService

class LocalServiceTests(unittest.TestCase):
    def test_isolated_service_lifecycle(self):
        service=LocalFriendsService()
        self.addCleanup(service.close)
        directory=Path(service.directory.name)
        self.assertTrue(directory.is_dir())
        self.assertEqual(service.server.server_address[0],"127.0.0.1")
        opener=build_opener(ProxyHandler({}))
        with opener.open(f"http://127.0.0.1:{service.port}/health",timeout=3) as response:
            self.assertEqual(json.load(response)["service"],"SparkyFriends")
        service.close()
        self.assertFalse(service.thread.is_alive())
        self.assertFalse(directory.exists())
        service.close()
