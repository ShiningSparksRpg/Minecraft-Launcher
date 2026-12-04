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

    def test_invalid_target_does_not_break_service(self):
        from urllib.request import Request
        from urllib.error import HTTPError
        service=LocalFriendsService()
        self.addCleanup(service.close)
        opener=build_opener(ProxyHandler({}))
        base=f"http://127.0.0.1:{service.port}"
        def post(path, payload, token=None):
            headers={"Content-Type":"application/json"}
            if token:
                headers["Authorization"]="Bearer "+token
            return opener.open(Request(base+path,data=json.dumps(payload).encode(),
                                       headers=headers,method="POST"),timeout=5)
        credentials={"nick":"BoundsQA","password":"synthetic-test-password"}
        with post("/register",credentials) as response:
            self.assertEqual(response.status,201)
        with post("/login",credentials) as response:
            token=json.load(response)["token"]
        for target in (0,-1,True,2**63,10**100):
            with self.assertRaises(HTTPError) as caught:
                post("/block",{"target":target},token)
            with caught.exception as response:
                self.assertEqual(response.code,400)
                self.assertEqual(json.load(response)["error"],"Request rejected")
        with opener.open(base+"/health",timeout=3) as response:
            self.assertEqual(response.status,200)

    def test_thread_start_failure_releases_resources(self):
        from unittest.mock import patch
        from social_api import local_service
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            with patch.object(local_service.tempfile,"tempdir",root), patch.object(local_service.threading.Thread,"start",side_effect=RuntimeError("test")):
                with self.assertRaisesRegex(RuntimeError,"test"):
                    LocalFriendsService()
            self.assertEqual(list(Path(root).iterdir()),[])
