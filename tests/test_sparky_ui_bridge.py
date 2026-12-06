import http.client
import threading
import unittest
from sparky_ui_bridge import FriendsBridge


class FriendsBridgeTests(unittest.TestCase):
    def test_only_authenticated_friends_action(self):
        opened = threading.Event()
        bridge = FriendsBridge(opened.set)
        self.addCleanup(bridge.close)
        env = bridge.environment()
        self.assertEqual(bridge.server.server_address[0],"127.0.0.1")
        def request(path, token, body=None):
            client = http.client.HTTPConnection("127.0.0.1",int(env["SPARKY_FRIENDS_PORT"]),timeout=3)
            try:
                client.request("POST",path,body=body,headers={"Authorization":"Bearer "+token})
                response = client.getresponse()
                response.read()
                return response.status
            finally:
                client.close()
        self.assertEqual(request("/friends","wrong"),403)
        self.assertEqual(request("/repair",env["SPARKY_FRIENDS_TOKEN"]),403)
        self.assertEqual(request("/friends",env["SPARKY_FRIENDS_TOKEN"],"data"),403)
        self.assertFalse(opened.is_set())
        self.assertEqual(request("/friends",env["SPARKY_FRIENDS_TOKEN"]),204)
        self.assertTrue(opened.wait(1))
        self.assertEqual(request("/friends",env["SPARKY_FRIENDS_TOKEN"]),429)
