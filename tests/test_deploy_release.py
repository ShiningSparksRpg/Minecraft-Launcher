import base64
import hashlib
import json
import os
import shutil
import tempfile
import unittest
import zipfile
from contextlib import ExitStack, contextmanager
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

    @contextmanager
    def isolated_publisher(self, root):
        private_key, public_key = root / "private.pem", root / "public.pem"
        deploy_release.run("openssl", "genpkey", "-algorithm", "Ed25519", "-out", str(private_key))
        deploy_release.run("openssl", "pkey", "-in", str(private_key), "-pubout", "-out", str(public_key))
        der = deploy_release.run("openssl", "pkey", "-pubin", "-in", str(public_key), "-outform", "DER")
        incoming, webroot = root / "incoming", root / "web"
        incoming.mkdir()
        overrides = {
            "INCOMING": incoming,
            "PROCESSED": root / "processed",
            "FAILED": root / "failed",
            "WEBROOT": webroot,
            "RELEASES": webroot / "releases",
            "MANIFESTS": webroot / "manifests",
            "PRIVATE_KEY": private_key,
            "PUBLIC_KEY": public_key,
            "EXPECTED_PUBLIC_KEY_B64": base64.b64encode(der[-32:]).decode("ascii"),
        }
        with ExitStack() as stack:
            for name, value in overrides.items():
                stack.enter_context(mock.patch.object(deploy_release, name, value))
            yield incoming, webroot

    def assert_coherent(self, webroot, version):
        manifest = (webroot / "manifests" / "release.json").read_bytes()
        page = (webroot / "index.html").read_bytes()
        payload, launcher_hash = deploy_release.verify_snapshot_content(manifest, page)
        self.assertEqual(payload["version"], version)
        self.assertEqual(launcher_hash, hashlib.sha256(b"launcher-binary").hexdigest())

    @unittest.skipUnless(os.name == "posix" and shutil.which("openssl"), "requires POSIX and OpenSSL")
    def test_published_version_directory_is_traversable_by_web_server(self):
        with tempfile.TemporaryDirectory() as temp, self.isolated_publisher(Path(temp)) as (incoming, webroot):
            deploy_release.process(self.make_archive(incoming))
            self.assert_coherent(webroot, "1.0.0")
            published = webroot / "releases" / "1.0.0"
            self.assertEqual(published.stat().st_mode & 0o777, 0o755)
            self.assertEqual((published / "SparkyLauncher-Setup-1.0.0.exe").stat().st_mode & 0o777, 0o644)
            page = (webroot / "index.html").read_text(encoding="utf-8")
            for label in ("Sparky Launcher", "Выберите платформу", "Windows 10 / 11", "macOS", "Linux", "Android", "Скоро"):
                self.assertIn(label, page)
            for label in ("Ed25519", "SHA-256", "Ice Side News 2"):
                self.assertNotIn(label, page)

    @unittest.skipUnless(os.name == "posix" and shutil.which("openssl"), "requires POSIX and OpenSSL")
    def test_identical_release_retry_is_idempotent(self):
        with tempfile.TemporaryDirectory() as temp, self.isolated_publisher(Path(temp)) as (incoming, webroot):
            archive = self.make_archive(incoming)
            first = deploy_release.process(archive)
            self.assertEqual(deploy_release.process(archive), first)
            self.assert_coherent(webroot, "1.0.0")

    @unittest.skipUnless(os.name == "posix" and shutil.which("openssl"), "requires POSIX and OpenSSL")
    def test_interruptions_before_activation_preserve_the_signed_baseline(self):
        for point in ("signing", "release_directory", "snapshot", "active_pointer"):
            with self.subTest(point=point), tempfile.TemporaryDirectory() as temp:
                with self.isolated_publisher(Path(temp)) as (incoming, webroot):
                    baseline = deploy_release.process(self.make_archive(incoming, version="1.0.23"))
                    candidate = self.make_archive(incoming, version="1.0.24")
                    replace_link = deploy_release.replace_link
                    rename = os.rename
                    write = deploy_release.write_durable

                    def fail_pointer(path, target):
                        if path.name == ".active-release":
                            raise InterruptedError("before active pointer replacement")
                        replace_link(path, target)

                    def fail_release(staging, target):
                        if target.name == "1.0.24":
                            raise InterruptedError("before release directory rename")
                        rename(staging, target)

                    def fail_snapshot(path, data):
                        if path.name == "index.html":
                            raise InterruptedError("while writing the snapshot")
                        write(path, data)

                    faults = {
                        "signing": mock.patch.object(deploy_release, "sign_manifest", side_effect=InterruptedError),
                        "release_directory": mock.patch.object(os, "rename", side_effect=fail_release),
                        "snapshot": mock.patch.object(deploy_release, "write_durable", side_effect=fail_snapshot),
                        "active_pointer": mock.patch.object(deploy_release, "replace_link", side_effect=fail_pointer),
                    }
                    with faults[point], self.assertRaises(InterruptedError):
                        deploy_release.process(candidate)
                    self.assertEqual(deploy_release.read_active_snapshot(), baseline)
                    self.assert_coherent(webroot, "1.0.23")
                    deploy_release.process(candidate)
                    self.assert_coherent(webroot, "1.0.24")

    @unittest.skipUnless(hasattr(os, "fork") and shutil.which("openssl"), "requires fork and OpenSSL")
    def test_process_exit_inside_pointer_swap_leaves_old_release_available(self):
        with tempfile.TemporaryDirectory() as temp, self.isolated_publisher(Path(temp)) as (incoming, webroot):
            baseline = deploy_release.process(self.make_archive(incoming, version="1.0.23"))
            candidate = self.make_archive(incoming, version="1.0.24")
            replace = os.replace
            process = os.fork()
            if process == 0:
                def exit_before_replace(source, target):
                    if target.name == ".active-release":
                        os._exit(73)
                    replace(source, target)

                try:
                    with mock.patch.object(os, "replace", side_effect=exit_before_replace):
                        deploy_release.process(candidate)
                finally:
                    os._exit(74)

            _, status = os.waitpid(process, 0)
            self.assertEqual(os.waitstatus_to_exitcode(status), 73)
            self.assertEqual(deploy_release.read_active_snapshot(), baseline)
            self.assert_coherent(webroot, "1.0.23")
            deploy_release.process(candidate)
            self.assert_coherent(webroot, "1.0.24")

    @unittest.skipUnless(os.name == "posix" and shutil.which("openssl"), "requires POSIX and OpenSSL")
    def test_interrupted_legacy_conversion_keeps_original_public_bytes(self):
        with tempfile.TemporaryDirectory() as temp, self.isolated_publisher(Path(temp)) as (incoming, webroot):
            baseline = deploy_release.process(self.make_archive(incoming, version="1.0.23"))
            original_paths = (webroot / "index.html", webroot / "manifests" / "release.json")
            original = [path.read_bytes() for path in original_paths]
            for path, data in zip(original_paths, original):
                path.unlink()
                path.write_bytes(data)
            (webroot / ".active-release").unlink()
            shutil.rmtree(webroot / ".release-snapshots")
            candidate = self.make_archive(incoming, version="1.0.24")
            replace_link = deploy_release.replace_link

            def interrupt_second_conversion(path, target):
                if path.name == "release.json":
                    raise InterruptedError("after switching the legacy page to an equivalent link")
                replace_link(path, target)

            with mock.patch.object(deploy_release, "replace_link", side_effect=interrupt_second_conversion):
                with self.assertRaises(InterruptedError):
                    deploy_release.process(candidate)
            self.assertEqual([path.read_bytes() for path in original_paths], original)
            self.assertEqual(deploy_release.read_active_snapshot(), baseline)
            self.assert_coherent(webroot, "1.0.23")
            deploy_release.process(candidate)
            self.assert_coherent(webroot, "1.0.24")

    @unittest.skipUnless(os.name == "posix" and shutil.which("openssl"), "requires POSIX and OpenSSL")
    def test_interrupted_after_activation_leaves_coherent_candidate_and_can_restore_baseline(self):
        with tempfile.TemporaryDirectory() as temp, self.isolated_publisher(Path(temp)) as (incoming, webroot):
            baseline = deploy_release.process(self.make_archive(incoming, version="1.0.23"))
            baseline_manifest = (webroot / "manifests" / "release.json").read_bytes()
            baseline_page = (webroot / "index.html").read_bytes()
            candidate = self.make_archive(incoming, version="1.0.24")
            replace_link = deploy_release.replace_link

            def interrupt_after_switch(path, target):
                replace_link(path, target)
                if path.name == ".active-release":
                    raise InterruptedError("after active pointer replacement")

            with mock.patch.object(deploy_release, "replace_link", side_effect=interrupt_after_switch):
                with self.assertRaises(InterruptedError):
                    deploy_release.process(candidate)
            self.assert_coherent(webroot, "1.0.24")
            active = deploy_release.read_active_snapshot()
            self.assertEqual(deploy_release.process(candidate), active)
            with self.assertRaisesRegex(ValueError, "Active release changed"):
                deploy_release.restore_snapshot(baseline, expected_active=baseline)
            deploy_release.restore_snapshot(baseline, expected_active=active)
            self.assert_coherent(webroot, "1.0.23")
            self.assertEqual((webroot / "manifests" / "release.json").read_bytes(), baseline_manifest)
            self.assertEqual((webroot / "index.html").read_bytes(), baseline_page)

    @unittest.skipUnless(os.name == "posix" and shutil.which("openssl"), "requires POSIX and OpenSSL")
    def test_restore_refuses_tampered_prior_files(self):
        with tempfile.TemporaryDirectory() as temp, self.isolated_publisher(Path(temp)) as (incoming, webroot):
            baseline = deploy_release.process(self.make_archive(incoming, version="1.0.23"))
            active = deploy_release.process(self.make_archive(incoming, version="1.0.24"))
            old_installer = webroot / "releases" / "1.0.23" / "SparkyLauncher-Setup-1.0.23.exe"
            old_installer.write_bytes(b"tampered")
            with self.assertRaisesRegex(ValueError, "Installer does not match signed manifest"):
                deploy_release.restore_snapshot(baseline, expected_active=active)
            self.assert_coherent(webroot, "1.0.24")

    @unittest.skipUnless(os.name == "posix" and shutil.which("openssl"), "requires POSIX and OpenSSL")
    def test_restore_recovers_from_a_damaged_active_installer(self):
        with tempfile.TemporaryDirectory() as temp, self.isolated_publisher(Path(temp)) as (incoming, webroot):
            baseline = deploy_release.process(self.make_archive(incoming, version="1.0.23"))
            active = deploy_release.process(self.make_archive(incoming, version="1.0.24"))
            broken_installer = webroot / "releases" / "1.0.24" / "SparkyLauncher-Setup-1.0.24.exe"
            broken_installer.write_bytes(b"damaged")
            deploy_release.restore_snapshot(baseline, expected_active=active)
            self.assert_coherent(webroot, "1.0.23")

    @unittest.skipUnless(os.name == "posix" and shutil.which("openssl"), "requires POSIX and OpenSSL")
    def test_publishing_an_old_version_does_not_replace_the_active_release(self):
        with tempfile.TemporaryDirectory() as temp, self.isolated_publisher(Path(temp)) as (incoming, webroot):
            deploy_release.process(self.make_archive(incoming, version="1.0.24"))
            archive = self.make_archive(incoming, version="1.0.23")
            with self.assertRaisesRegex(ValueError, "cannot downgrade"):
                deploy_release.process(archive)
            self.assert_coherent(webroot, "1.0.24")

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
