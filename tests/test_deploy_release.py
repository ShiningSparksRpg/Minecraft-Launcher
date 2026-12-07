import hashlib
import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from deployment import deploy_release
from deployment.deploy_release import parse_sums, safe_extract


class ReleaseBundleTests(unittest.TestCase):
    def make_archive(self, root, *, version="1.0.0", bad_path=False, bad_hash=False):
        installer = f"SparkyLauncher-Setup-{version}.exe"
        exe_data = b"launcher-binary"
        installer_data = b"installer-binary"
        sums = [
            f"{hashlib.sha256(exe_data).hexdigest()}  SparkyLauncher.exe",
            f"{'0' * 64 if bad_hash else hashlib.sha256(installer_data).hexdigest()}  {installer}",
        ]
        metadata = json.dumps({"version": version, "commit": "a" * 40}).encode()
        archive_path = root / "release.zip"
        with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("../SparkyLauncher.exe" if bad_path else "SparkyLauncher.exe", exe_data)
            archive.writestr(installer, installer_data)
            archive.writestr("release-meta.json", metadata)
            archive.writestr("SHA256SUMS", "\n".join(sums) + "\n")
        return archive_path

    def test_parse_sums_requires_exact_file_set(self):
        digest = "a" * 64
        self.assertEqual(parse_sums(f"{digest}  launcher.exe\n", {"launcher.exe"}),
                         {"launcher.exe": digest})
        with self.assertRaises(ValueError):
            parse_sums(f"{digest}  launcher.exe\n", {"other.exe"})

    def test_valid_release_bundle_extracts_and_verifies(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = self.make_archive(root)
            staging = root / "stage"
            staging.mkdir()
            metadata, files = safe_extract(archive, staging)
            self.assertEqual(metadata["version"], "1.0.0")
            self.assertEqual(set(files), {"SparkyLauncher.exe", "SparkyLauncher-Setup-1.0.0.exe"})
            self.assertEqual(files["SparkyLauncher.exe"].read_bytes(), b"launcher-binary")

    def test_rejects_symlink_archive(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = self.make_archive(root)
            link = root / "release-link.zip"
            link.symlink_to(archive)
            with self.assertRaises(ValueError):
                safe_extract(link, root / "stage")

    def test_published_version_directory_is_traversable_by_web_server(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            incoming = root / "incoming"
            processed = root / "processed"
            failed = root / "failed"
            releases = root / "web" / "releases"
            manifests = root / "web" / "manifests"
            for directory in (incoming, processed, failed, releases, manifests):
                directory.mkdir(parents=True, exist_ok=True)
            archive = self.make_archive(incoming)
            with (
                mock.patch.object(deploy_release, "verify_publisher_keys"),
                mock.patch.object(deploy_release, "PROCESSED", processed),
                mock.patch.object(deploy_release, "FAILED", failed),
                mock.patch.object(deploy_release, "WEBROOT", root / "web"),
                mock.patch.object(deploy_release, "RELEASES", releases),
                mock.patch.object(deploy_release, "MANIFESTS", manifests),
                mock.patch.object(deploy_release, "sign_manifest", return_value=b'{"test":true}\n'),
            ):
                deploy_release.process(archive)
            published = releases / "1.0.0"
            self.assertTrue(published.is_dir())
            self.assertTrue((published / "SparkyLauncher-Setup-1.0.0.exe").is_file())
            if os.name == "posix":
                self.assertEqual(published.stat().st_mode & 0o777, 0o755)
                self.assertEqual((published / "SparkyLauncher-Setup-1.0.0.exe").stat().st_mode & 0o777, 0o644)
            self.assertTrue((manifests / "release.json").is_file())
            page = (root / "web" / "index.html").read_text(encoding="utf-8")
            self.assertIn("Sparky Launcher", page)
            self.assertIn("/launcher/releases/1.0.0/SparkyLauncher-Setup-1.0.0.exe", page)
            self.assertIn("Выберите платформу", page)
            self.assertIn("Windows 10 / 11", page)
            self.assertIn("macOS", page)
            self.assertIn("Linux", page)
            self.assertIn("Android", page)
            self.assertIn("Скоро", page)
            self.assertNotIn("Ed25519", page)
            self.assertNotIn("SHA-256", page)
            self.assertNotIn("Ice Side News 2", page)

    def test_identical_release_retry_is_idempotent(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            incoming = root / "incoming"
            processed = root / "processed"
            failed = root / "failed"
            webroot = root / "web"
            releases = webroot / "releases"
            manifests = webroot / "manifests"
            for directory in (incoming, processed, failed, releases, manifests):
                directory.mkdir(parents=True, exist_ok=True)
            archive = self.make_archive(incoming)
            with (
                mock.patch.object(deploy_release, "verify_publisher_keys"),
                mock.patch.object(deploy_release, "WEBROOT", webroot),
                mock.patch.object(deploy_release, "PROCESSED", processed),
                mock.patch.object(deploy_release, "FAILED", failed),
                mock.patch.object(deploy_release, "RELEASES", releases),
                mock.patch.object(deploy_release, "MANIFESTS", manifests),
                mock.patch.object(deploy_release, "sign_manifest", return_value=b'{"test":true}\\n'),
            ):
                deploy_release.process(archive)
                deploy_release.process(archive)
            self.assertTrue((releases / "1.0.0" / "SparkyLauncher-Setup-1.0.0.exe").is_file())
            self.assertTrue((manifests / "release.json").is_file())

    def test_opt_in_publishes_separately_signed_manifests_over_identical_installer(self):
        import base64
        from deployment.verify_public_release import verify_signature
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = self.make_archive(root)
            private = root / "private.pem"
            public = root / "public.pem"
            deploy_release.run("openssl", "genpkey", "-algorithm", "ED25519", "-out", str(private))
            deploy_release.run("openssl", "pkey", "-in", str(private), "-pubout", "-out", str(public))
            der = deploy_release.run("openssl", "pkey", "-pubin", "-in", str(public), "-outform", "DER")
            public_b64 = base64.b64encode(der[-32:]).decode()
            legacy = root / "legacy"
            project = legacy / "project-online"
            with mock.patch.multiple(deploy_release,
                WEBROOT=legacy, RELEASES=legacy / "releases", MANIFESTS=legacy / "manifests",
                PROJECT_WEBROOT=project, PROCESSED=root / "processed", FAILED=root / "failed",
                PRIVATE_KEY=private, PUBLIC_KEY=public, EXPECTED_PUBLIC_KEY_B64=public_b64,
            ):
                deploy_release.process(archive)
                self.assertFalse(project.exists())
                previous_umask = os.umask(0o077)
                try:
                    deploy_release.process(archive, stage_project=True)
                finally:
                    os.umask(previous_umask)
                self.assertEqual(project.stat().st_mode & 0o777, 0o755)
                self.assertEqual((project / "manifests").stat().st_mode & 0o777, 0o755)
            releases = []
            for folder, origin in [(legacy, deploy_release.LEGACY_ORIGIN), (project, deploy_release.PROJECT_ORIGIN)]:
                envelope = json.loads((folder / "manifests" / "release.json").read_bytes())
                payload = envelope["payload"]
                verify_signature(payload, envelope["signature"], public_b64)
                self.assertEqual(payload["url"], origin + "/launcher/releases/1.0.0/SparkyLauncher-Setup-1.0.0.exe")
                page = (folder / "index.html").read_text(encoding="utf-8")
                self.assertIn(payload["url"], page)
                self.assertIn(origin + "/", page)
                releases.append(payload)
            self.assertEqual(releases[0]["sha256"], releases[1]["sha256"])
            self.assertEqual(releases[0]["size"], releases[1]["size"])

    def test_project_only_preserves_legacy_public_release_and_blocks_downgrades(self):
        def fake_signed(payload, staging):
            return json.dumps({"payload": payload, "signature": "fixture"}).encode()

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            baseline_input, next_input = root / "baseline", root / "next"
            baseline_input.mkdir()
            next_input.mkdir()
            baseline = self.make_archive(baseline_input, version="1.0.25")
            next_release = self.make_archive(next_input, version="1.0.26")
            web = root / "web"
            project = web / "project-online"
            with mock.patch.multiple(deploy_release,
                WEBROOT=web, RELEASES=web / "releases", MANIFESTS=web / "manifests",
                PROJECT_WEBROOT=project, PROCESSED=root / "processed", FAILED=root / "failed",
                verify_publisher_keys=mock.DEFAULT, sign_manifest=mock.DEFAULT,
            ) as mocked:
                mocked["sign_manifest"].side_effect = fake_signed
                deploy_release.process(baseline)
                legacy = {path: path.read_bytes() for path in (web / "index.html", web / "manifests" / "release.json")}
                deploy_release.process(next_release, stage_project=True, publish_legacy=False)
                for path, data in legacy.items():
                    self.assertEqual(path.read_bytes(), data)
                online = project / "manifests" / "release.json"
                payload = json.loads(online.read_bytes())["payload"]
                self.assertEqual(payload["version"], "1.0.26")
                self.assertIn("https://sparky-project.online/", payload["url"])
                self.assertTrue((web / "releases" / "1.0.26" / "SparkyLauncher-Setup-1.0.26.exe").is_file())
                previous_online = online.read_bytes()
                with self.assertRaisesRegex(ValueError, "downgrade"):
                    deploy_release.process(baseline, stage_project=True, publish_legacy=False)
                self.assertEqual(online.read_bytes(), previous_online)
                for path, data in legacy.items():
                    self.assertEqual(path.read_bytes(), data)

    def test_archive_prefix_isolation(self):
        for mode, accepted, rejected in (("0", "release-1.0.26.zip", "project-release-1.0.26.zip"),
                                           ("1", "release-1.0.26.zip", "project-release-1.0.26.zip"),
                                           ("only", "project-release-1.0.26.zip", "release-1.0.26.zip")):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                incoming, processed, failed = (root / part for part in ("incoming", "processed", "failed"))
                incoming.mkdir()
                processed.mkdir()
                for name in (accepted, rejected, "project-release-other.zip.part"):
                    (incoming / name).write_bytes(b"fixture")
                with mock.patch.dict(os.environ, {"SPARKY_STAGE_PROJECT_RELEASE": mode}), mock.patch.multiple(
                    deploy_release, INCOMING=incoming, PROCESSED=processed, FAILED=failed, process=mock.DEFAULT
                ) as mocked:
                    self.assertEqual(deploy_release.main(), 0)
                    mocked["process"].assert_called_once_with(incoming / accepted, stage_project=mode!="0",
                        publish_legacy=mode!="only")
                self.assertTrue((processed / accepted).is_file())
                self.assertIn("prefix does not match", (failed / (rejected + ".error")).read_text())
                self.assertTrue((incoming / "project-release-other.zip.part").is_file())

    def test_project_output_rejects_symlink_before_writing(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            web = root / "web"
            web.mkdir()
            outside = root / "outside"
            outside.mkdir()
            project = web / "project-online"
            project.symlink_to(outside, target_is_directory=True)
            with mock.patch.multiple(deploy_release, WEBROOT=web, PROJECT_WEBROOT=project):
                with self.assertRaisesRegex(RuntimeError, "Unsafe project publisher directory"):
                    deploy_release._prepare_project_output()
            self.assertEqual(list(outside.iterdir()), [])

    def test_rejects_path_traversal(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = self.make_archive(root, bad_path=True)
            with self.assertRaises(ValueError):
                safe_extract(archive, root / "stage")

    def test_rejects_checksum_mismatch(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = self.make_archive(root, bad_hash=True)
            staging = root / "stage"
            staging.mkdir()
            with self.assertRaises(ValueError):
                safe_extract(archive, staging)

    def test_rejects_non_semver_version(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = self.make_archive(root, version="1.0.0/evil")
            with self.assertRaises(ValueError):
                safe_extract(archive, root / "stage")


if __name__ == "__main__":
    unittest.main()
