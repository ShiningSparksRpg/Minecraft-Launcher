import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import modrinth_catalog as mc


def response(payload, status=200):
    item = MagicMock()
    item.status_code = status
    item.content = json.dumps(payload).encode()
    item.json.return_value = payload
    item.headers = {}
    item.__enter__.return_value = item
    item.iter_content.return_value = []
    return item


class ModrinthCatalogTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.game = self.root / "game"
        self.game.mkdir()

    def test_search_only_returns_matching_project_type_and_profile(self):
        payload = {"hits": [
            {"project_type": "mod", "project_id": "good", "slug": "good", "title": "Good",
             "loaders": ["fabric"], "versions": ["1.21.1"]},
            {"project_type": "modpack", "project_id": "pack", "loaders": ["fabric"], "versions": ["1.21.1"]},
            {"project_type": "mod", "project_id": "wrong", "loaders": ["forge"], "versions": ["1.21.1"]},
            {"project_type": "mod", "project_id": "old", "loaders": ["fabric"], "versions": ["1.20.1"]},
        ]}
        with patch.object(mc, "_get_json", return_value=payload):
            result = mc.search_mods("map", "1.21.1", "fabric")
        self.assertEqual([x["project_id"] for x in result], ["good"])

    def test_search_cache_reuses_compatible_results_without_mutable_aliases(self):
        mc._SEARCH_CACHE.clear()
        payload = {"hits": [{
            "project_type": "mod", "project_id": "cached", "slug": "cached",
            "title": "Cached Mod", "loaders": ["fabric"], "versions": ["1.21.1"],
        }]}
        with patch.object(mc, "_get_json", return_value=payload) as fetch:
            first = mc.search_mods("Sodium", "1.21.1", "fabric")
            first[0]["title"] = "changed by caller"
            second = mc.search_mods("sodium", "1.21.1", "fabric")
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual(second[0]["title"], "Cached Mod")

    def test_compatible_versions_filter_response_again(self):
        data = [
            {"id": "ok", "game_versions": ["1.21.1"], "loaders": ["fabric"]},
            {"id": "wrong", "game_versions": ["1.20.1"], "loaders": ["fabric"]},
            {"id": "wrong-loader", "game_versions": ["1.21.1"], "loaders": ["forge"]},
        ]
        with patch.object(mc, "_get_json", return_value=data):
            result = mc.compatible_versions("project123", "1.21.1", "fabric")
        self.assertEqual([x["id"] for x in result], ["ok"])

    def test_download_verifies_sha512(self):
        data = b"trusted mod"
        item = MagicMock()
        item.status_code = 200
        item.headers = {"Content-Length": str(len(data))}
        item.iter_content.return_value = [data]
        item.__enter__.return_value = item
        with patch.object(mc.requests, "get", return_value=item):
            actual = mc._download_verified("https://cdn.modrinth.com/data/a/file.jar",
                                            {"sha512": hashlib.sha512(data).hexdigest()})
        self.assertEqual(actual, data)

    def test_download_rejects_hash_mismatch(self):
        item = MagicMock()
        item.status_code = 200
        item.headers = {}
        item.iter_content.return_value = [b"evil"]
        item.__enter__.return_value = item
        with patch.object(mc.requests, "get", return_value=item):
            with self.assertRaises(mc.ModrinthError):
                mc._download_verified("https://cdn.modrinth.com/data/a/file.jar",
                                       {"sha1": "0" * 40})

    def test_download_rejects_untrusted_host(self):
        with self.assertRaises(mc.ModrinthError):
            mc._download_verified("https://evil.example/mod.jar", {"sha1": "0" * 40})

    def test_download_rejects_redirect(self):
        item = MagicMock()
        item.status_code = 302
        item.headers = {"Location": "https://evil.example/payload"}
        item.iter_content.return_value = []
        item.__enter__.return_value = item
        with patch.object(mc.requests, "get", return_value=item):
            with self.assertRaises(mc.ModrinthError):
                mc._download_verified("https://cdn.modrinth.com/data/a/file.jar",
                                       {"sha1": "0" * 40})

    def test_project_install_resolves_required_dependencies(self):
        jar = b"jar content"
        primary = {"game_versions": ["1.21.1"], "loaders": ["fabric"],
                   "files": [{"filename": "main.jar", "url": "https://cdn.modrinth.com/main.jar",
                              "hashes": {"sha1": hashlib.sha1(jar).hexdigest()}, "primary": True}],
                   "dependencies": [{"project_id": "dependency", "dependency_type": "required"}]}
        dependency = {"game_versions": ["1.21.1"], "loaders": ["fabric"],
                      "files": [{"filename": "dependency.jar", "url": "https://cdn.modrinth.com/dep.jar",
                                 "hashes": {"sha1": hashlib.sha1(jar).hexdigest()}, "primary": True}],
                      "dependencies": []}
        with patch.object(mc, "compatible_versions", side_effect=[[primary], [dependency]]), \
             patch.object(mc, "_download_verified", return_value=jar):
            result = mc.install_catalog_mod("main-project", self.game, "1.21.1", "fabric")
        self.assertEqual(result["installed_files"], 2)
        self.assertTrue((self.game / "mods" / "main.jar").is_file())
        self.assertTrue((self.game / "mods" / "dependency.jar").is_file())

    def _pack(self, path, *, minecraft="1.21.1", loader="fabric", traversal=False):
        index = {
            "formatVersion": 1,
            "game": "minecraft",
            "versionId": "test-pack",
            "name": "Test Pack",
            "dependencies": {"minecraft": minecraft, "fabric-loader": "0.16.0"} if loader == "fabric"
                            else {"minecraft": minecraft, "forge": "1.0"},
            "files": [{
                "path": "../outside.jar" if traversal else "mods/test.jar",
                "hashes": {"sha1": hashlib.sha1(b"mod").hexdigest()},
                "downloads": ["https://cdn.modrinth.com/mod.jar"],
                "env": {"client": "required", "server": "required"},
            }],
        }
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("modrinth.index.json", json.dumps(index))
            archive.writestr("overrides/config/test.json", '{"theme":"base"}')
            archive.writestr("client-overrides/config/test.json", '{"theme":"client"}')

    def test_modpack_installs_verified_files_and_overrides(self):
        pack = self.root / "pack.mrpack"
        self._pack(pack)
        with patch.object(mc, "_download_verified", return_value=b"mod"):
            result = mc.install_modrinth_modpack(pack, self.game, "1.21.1", "fabric")
        self.assertEqual(result["installed_files"], 2)
        self.assertEqual((self.game / "mods" / "test.jar").read_bytes(), b"mod")
        self.assertEqual(json.loads((self.game / "config" / "test.json").read_text()), {"theme": "client"})

    def test_modpack_rejects_minecraft_version_mismatch_before_download(self):
        pack = self.root / "pack.mrpack"
        self._pack(pack, minecraft="1.20.1")
        with patch.object(mc, "_download_verified") as download:
            with self.assertRaises(mc.ModrinthError):
                mc.install_modrinth_modpack(pack, self.game, "1.21.1", "fabric")
        download.assert_not_called()

    def test_modpack_rejects_loader_mismatch_before_download(self):
        pack = self.root / "pack.mrpack"
        self._pack(pack, loader="forge")
        with patch.object(mc, "_download_verified") as download:
            with self.assertRaises(mc.ModrinthError):
                mc.install_modrinth_modpack(pack, self.game, "1.21.1", "fabric")
        download.assert_not_called()

    def test_modpack_rejects_zip_slip_before_download(self):
        pack = self.root / "pack.mrpack"
        self._pack(pack, traversal=True)
        with patch.object(mc, "_download_verified") as download:
            with self.assertRaises(mc.ModrinthError):
                mc.install_modrinth_modpack(pack, self.game, "1.21.1", "fabric")
        download.assert_not_called()
        self.assertFalse((self.root / "outside.jar").exists())

    def test_install_never_overwrites_existing_user_mod(self):
        folder = self.game / "mods"
        folder.mkdir()
        (folder / "main.jar").write_bytes(b"personal")
        with patch.object(mc, "compatible_versions", return_value=[{
            "game_versions": ["1.21.1"], "loaders": ["fabric"],
            "files": [{"filename": "main.jar", "url": "https://cdn.modrinth.com/main.jar",
                       "hashes": {"sha1": hashlib.sha1(b"new").hexdigest()}, "primary": True}],
            "dependencies": [],
        }]), patch.object(mc, "_download_verified", return_value=b"new"):
            with self.assertRaises(FileExistsError):
                mc.install_catalog_mod("project", self.game, "1.21.1", "fabric")
        self.assertEqual((folder / "main.jar").read_bytes(), b"personal")


    def test_pinned_required_dependency_is_recursively_resolved(self):
        jar = b"dep"
        root_version = {"id": "root-version", "game_versions": ["1.21.1"], "loaders": ["fabric"],
            "files": [{"filename": "root.jar", "url": "https://cdn.modrinth.com/root.jar",
                       "hashes": {"sha1": hashlib.sha1(jar).hexdigest()}, "primary": True}],
            "dependencies": [{"version_id": "pinned-dep", "dependency_type": "required"}]}
        pinned = {"id": "pinned-dep", "game_versions": ["1.21.1"], "loaders": ["fabric"],
            "files": [{"filename": "pinned.jar", "url": "https://cdn.modrinth.com/pinned.jar",
                       "hashes": {"sha1": hashlib.sha1(jar).hexdigest()}, "primary": True}],
            "dependencies": []}
        with patch.object(mc, "compatible_versions", return_value=[root_version]), \
             patch.object(mc, "_get_json", return_value=pinned), \
             patch.object(mc, "_download_verified", return_value=jar):
            result = mc.install_catalog_mod("root-project", self.game, "1.21.1", "fabric")
        self.assertEqual(result["installed_files"], 2)
        self.assertTrue((self.game / "mods" / "pinned.jar").is_file())

    def test_modpack_skips_optional_client_files(self):
        pack = self.root / "optional.mrpack"
        self._pack(pack)
        # Add an optional entry to the manifest and verify it is not downloaded.
        with zipfile.ZipFile(pack, "r") as source:
            entries = {name: source.read(name) for name in source.namelist()}
        index = json.loads(entries["modrinth.index.json"])
        index["files"].append({
            "path": "mods/optional.jar",
            "hashes": {"sha1": hashlib.sha1(b"optional").hexdigest()},
            "downloads": ["https://cdn.modrinth.com/optional.jar"],
            "env": {"client": "optional", "server": "optional"},
        })
        with zipfile.ZipFile(pack, "w") as archive:
            archive.writestr("modrinth.index.json", json.dumps(index))
            for name, data in entries.items():
                if name != "modrinth.index.json":
                    archive.writestr(name, data)
        with patch.object(mc, "_download_verified", return_value=b"mod") as download:
            mc.install_modrinth_modpack(pack, self.game, "1.21.1", "fabric")
        self.assertEqual(download.call_count, 1)
        self.assertFalse((self.game / "mods" / "optional.jar").exists())


if __name__ == "__main__":
    unittest.main()
