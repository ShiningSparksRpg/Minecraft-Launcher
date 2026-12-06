import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from deployment.release_request import load_request, make_upgrade_input, prepare, upgrade_evidence

EXAMPLE = Path(__file__).resolve().parents[1] / "deployment/requests/promote-1.0.24.json"
INSTALLER = "SparkyLauncher-Setup-1.0.24.exe"
EXE = "SparkyLauncher.exe"
START, UPLOAD, END = "2026-12-06T14:00:00Z", "2026-12-06T14:01:00Z", "2026-12-06T14:02:00Z"


class ReleaseRequestTests(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.request_file = self.root / EXAMPLE.name
        self.request = load_request(EXAMPLE)
        self.candidate_zip = self.root / "candidate.zip"
        self.upgrade_zip = self.root / "upgrade.zip"
        self.output = self.root / "output.zip"
        self.exe_bytes, self.installer_bytes = b"example executable", b"example installer"
        self.request["exe_sha256"] = hashlib.sha256(self.exe_bytes).hexdigest()
        self.request["installer_sha256"] = hashlib.sha256(self.installer_bytes).hexdigest()
        self.evidence, self.baseline = upgrade_evidence(self.request)
        self.api = {}
        self.write_qa("windows_qa", self.candidate_zip, {
            f"dist/{EXE}": self.exe_bytes, f"installer/{INSTALLER}": self.installer_bytes,
        })
        self.write_upgrade()

    def write_qa(self, phase, artifact, files):
        qa = self.request[phase]
        with zipfile.ZipFile(artifact, "w") as archive:
            for name, value in files.items():
                archive.writestr(name, value)
        qa["archive_sha256"] = hashlib.sha256(artifact.read_bytes()).hexdigest()
        identity = {"id": self.request["repository_id"], "full_name": self.request["repository"]}
        run, attempt = qa["run_id"], qa["run_attempt"]
        self.api[f"runs/{run}/attempts/{attempt}"] = {
            "id": run, "conclusion": "success", "status": "completed", "path": qa["workflow_path"],
            "event": "push", "workflow_id": qa["workflow_id"], "head_branch": qa["branch"],
            "head_sha": qa["commit"], "repository": identity, "head_repository": identity,
            "run_attempt": attempt,
        }
        jobs = [{
            "name": name, "status": "completed", "conclusion": "success",
            "started_at": START, "completed_at": END,
        } for name in qa["required_jobs"]]
        self.api[f"runs/{run}/attempts/{attempt}/jobs?per_page=100"] = [{"total_count": len(jobs), "jobs": jobs}]
        self.api[f'artifacts/{qa["artifact_id"]}'] = {
            "name": qa["artifact_name"], "id": qa["artifact_id"], "expired": False, "created_at": UPLOAD,
            "digest": "sha256:" + qa["archive_sha256"], "size_in_bytes": artifact.stat().st_size,
            "workflow_run": {
                "id": run, "head_sha": qa["commit"], "head_branch": qa["branch"],
                "repository_id": identity["id"], "head_repository_id": identity["id"],
            },
        }

    def write_upgrade(self):
        self.write_qa("upgrade_qa", self.upgrade_zip, {
            EXE: self.exe_bytes, INSTALLER: self.installer_bytes,
            "verified.json": json.dumps(self.evidence), "policy.json": json.dumps(self.baseline),
        })

    def github_json(self, endpoint, *, paginate=False):
        return self.api[endpoint.split("/actions/", 1)[1]]

    def prepare(self):
        self.request_file.write_text(json.dumps(self.request), encoding="utf-8")
        request = load_request(self.request_file)
        prepare(request, self.candidate_zip, self.upgrade_zip, self.output, self.github_json)

    def test_prepares_verified_bundle(self):
        self.prepare()
        with zipfile.ZipFile(self.output) as bundle:
            self.assertEqual(bundle.read(INSTALLER), self.installer_bytes)
            self.assertEqual(bundle.read(EXE), self.exe_bytes)
            metadata = json.loads(bundle.read("release-meta.json"))
            self.assertEqual(metadata["upgrade_run_id"], 47660127950)
            self.assertEqual(metadata["baseline_version"], "1.0.23")

    def test_creates_deterministic_bundle(self):
        self.prepare()
        first = self.output.read_bytes()
        self.prepare()
        self.assertEqual(self.output.read_bytes(), first)
        with zipfile.ZipFile(self.output) as bundle:
            self.assertTrue(all(entry.date_time == (1980, 1, 1, 0, 0, 0) for entry in bundle.infolist()))

    def test_candidate_only_accepts_draft_and_cannot_stage_a_release(self):
        self.request["upgrade_qa"] = None
        self.request_file.write_text(json.dumps(self.request), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Unexpected QA selector"):
            load_request(self.request_file)
        request = load_request(self.request_file, candidate_only=True)
        make_upgrade_input(request, self.candidate_zip, self.output, self.github_json)
        with zipfile.ZipFile(self.output) as bundle:
            self.assertEqual(set(bundle.namelist()), {EXE, INSTALLER, "verified.json", "policy.json"})

    def test_refuses_untrusted_workflow_or_missing_jobs(self):
        for field, altered in (("workflow_id", 9), ("required_jobs", ["launcher-tests"])):
            with self.subTest(field=field):
                original = self.request["windows_qa"][field]
                self.request["windows_qa"][field] = altered
                with self.assertRaisesRegex(ValueError, "Untrusted Windows QA policy"):
                    self.prepare()
                self.request["windows_qa"][field] = original

    def test_refuses_changed_archive_with_expected_size(self):
        content = bytearray(self.candidate_zip.read_bytes())
        content[1] ^= 1
        self.candidate_zip.write_bytes(content)
        with self.assertRaisesRegex(ValueError, "ZIP SHA-256 mismatch"):
            self.prepare()
        self.assertFalse(self.output.exists())

    def test_refuses_upgrade_for_different_artifact(self):
        self.evidence["artifact_id"] = 15987764436
        self.write_upgrade()
        with self.assertRaisesRegex(ValueError, "Upgrade evidence does not bind this candidate"):
            self.prepare()

    def test_refuses_upgrade_for_different_baseline(self):
        self.baseline["baseline_installer_sha256"] = "0" * 64
        self.write_upgrade()
        with self.assertRaisesRegex(ValueError, "Upgrade evidence baseline mismatch"):
            self.prepare()

    def test_refuses_failed_required_job(self):
        attempt = self.api["runs/47658752204/attempts/1/jobs?per_page=100"]
        attempt[0]["jobs"][-1]["conclusion"] = "failure"
        with self.assertRaisesRegex(ValueError, "lacks a unique successful job"):
            self.prepare()

    def test_refuses_artifact_from_different_attempt(self):
        self.api["artifacts/15991258205"]["created_at"] = "2026-12-06T13:59:00Z"
        with self.assertRaisesRegex(ValueError, "outside the expected job"):
            self.prepare()

    def test_refuses_expired_artifact(self):
        self.api["artifacts/15991258205"]["expired"] = True
        with self.assertRaisesRegex(ValueError, "unexpected expired"):
            self.prepare()

    def test_refuses_fork_run(self):
        run = self.api["runs/47658752204/attempts/1"]
        run["head_repository"] = {**run["head_repository"], "id": 9}
        with self.assertRaisesRegex(ValueError, "unexpected head_repository"):
            self.prepare()

    def test_accepts_generic_upgrade_workflow_only_on_main(self):
        qa = self.request["upgrade_qa"]
        qa["workflow_id"] = 456789
        qa["workflow_path"] = ".github/workflows/check-launcher-upgrade.yml"
        qa["branch"] = "main"
        qa["artifact_name"] = "SparkyLauncher-1.0.24-Isolated-Upgrade-QA"
        self.write_upgrade()
        self.api["workflows/check-launcher-upgrade.yml"] = {"id": 456789, "path": qa["workflow_path"]}
        self.api["runs/47660127950/attempts/1"]["event"] = "workflow_dispatch"
        self.prepare()
        qa["branch"] = "other"
        with self.assertRaisesRegex(ValueError, "Untrusted upgrade QA policy"):
            self.prepare()

    def test_refuses_duplicate_json_keys(self):
        text = self.request_file.read_text() if self.request_file.exists() else EXAMPLE.read_text()
        self.request_file.write_text(text.replace('"schema": 1,', '"schema": 1, "schema": 1,'))
        with self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
            load_request(self.request_file)


if __name__ == "__main__":
    unittest.main()
