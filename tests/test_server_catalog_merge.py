import unittest
from catalog_bridge import merge_servers


class ServerCatalogMergeTests(unittest.TestCase):
    def test_aliases_keep_local_identity_and_live_metadata(self):
        public = [{"name": "Public", "address": "play.example.net", "online": True, "version": "1.21.11"}]
        local = [{"name": "Мой сервер", "address": "PLAY.example.net:25565", "favorite": True}]
        rows = merge_servers(local, public)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["address"], "play.example.net:25565")
        self.assertEqual(rows[0]["name"], "Мой сервер")
        self.assertTrue(rows[0]["favorite"])
        self.assertTrue(rows[0]["online"])
        self.assertEqual(rows[0]["version"], "1.21.11")

    def test_invalid_addresses_ignored_and_nondefault_port_separate(self):
        rows = merge_servers([], [None, {"address": "https://example.net"},
                                    {"address": "play.example.net"}, {"address": "play.example.net:25566"}])
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["name"], "play.example.net")
        self.assertFalse(rows[0]["favorite"])
