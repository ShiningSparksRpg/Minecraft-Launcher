#!/usr/bin/env python3
"""Promote only an exact successful Windows QA artifact, preserving the old signed release."""
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path
from verify_public_release import fetch, verify_signature, verify_once, MANIFEST_URL, BASE

ROOT = Path(__file__).resolve().parent
LOCK = json.loads((ROOT / "approved-windows-release.json").read_text())
KEY = re.search(r'^PUBLISHER_PUBLIC_KEY\s*=\s*["\x27]([^"\x27]+)', (ROOT.parent / "config.py").read_text(encoding="utf-8"), re.M).group(1)
VERSION = LOCK["version"]
OLD = LOCK["previous_version"]
assert re.fullmatch(r"\d+\.\d+\.\d+", VERSION)
assert re.fullmatch(r"\d+\.\d+\.\d+", OLD)
assert tuple(map(int, VERSION.split("."))) > tuple(map(int, OLD.split(".")))
assert re.search(r'^APP_VERSION\s*=\s*["\x27]([^"\x27]+)', (ROOT.parent / "config.py").read_text(encoding="utf-8"), re.M).group(1) == VERSION
INSTALLER = f"SparkyLauncher-Setup-{VERSION}.exe"
OUT = Path("release")
OUT.mkdir(exist_ok=True)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def prepare():
    run = json.loads(Path("qa-run.json").read_text())
    artifact = json.loads(Path("qa-artifact.json").read_text())
    assert run["id"] == LOCK["qa_run_id"]
    assert run["head_sha"] == LOCK["source_commit"]
    assert run["status"] == "completed" and run["conclusion"] == "success"
    assert run["name"] == "Sparky Launcher Windows QA"
    assert artifact["id"] == LOCK["artifact_id"] and artifact["name"] == LOCK["artifact_name"]
    assert artifact["workflow_run"]["id"] == run["id"] and not artifact["expired"]
    assert artifact["digest"] == "sha256:" + LOCK["artifact_sha256"]
    archive = Path("tested-qa.zip")
    assert archive.stat().st_size == artifact["size_in_bytes"] and archive.stat().st_size <= 180 * 1024**2
    assert digest(archive.read_bytes()) == LOCK["artifact_sha256"]
    expected = {"dist/SparkyLauncher.exe", "installer/" + INSTALLER}
    with zipfile.ZipFile(archive) as z:
        entries = [item for item in z.infolist() if not item.is_dir()]
        assert len(entries) == 2 and {i.filename for i in entries} == expected
        assert all(0 < i.file_size <= 150*1024**2 for i in entries)
        binaries = {Path(i.filename).name: z.read(i) for i in entries}
    for data in binaries.values():
        assert data[:2] == b"MZ"
    checksums = "".join(digest(data) + "  " + name + "\n" for name, data in binaries.items())
    meta = {"version": VERSION, "commit": LOCK["source_commit"], "qa_run_id": run["id"], "artifact_id": artifact["id"]}
    with zipfile.ZipFile(OUT/"release.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in binaries.items():
            z.writestr(name, data)
        z.writestr("SHA256SUMS", checksums)
        z.writestr("release-meta.json", json.dumps(meta))
    (OUT/"expected-installer.json").write_text(json.dumps({"sha256": digest(binaries[INSTALLER]), "size": len(binaries[INSTALLER])}))
    print("Verified exact tested artifact; installer SHA256:", digest(binaries[INSTALLER]))


def backup():
    old_manifest = fetch(MANIFEST_URL)
    envelope = json.loads(old_manifest)
    payload = envelope["payload"]
    verify_signature(payload, envelope["signature"], KEY)
    assert payload["version"] == OLD, "Unexpected current public release; refusing to overwrite"
    name = f"SparkyLauncher-Setup-{OLD}.exe"
    expected_url = BASE + f"releases/{OLD}/{name}"
    assert payload["url"] == expected_url
    assert payload["sha256"].lower() == LOCK["previous_installer_sha256"]
    old_installer = fetch(expected_url, timeout=90)
    assert len(old_installer) == payload["size"] and digest(old_installer) == payload["sha256"].lower()
    target = Path("rollback")
    target.mkdir(exist_ok=False)
    (target/"release.json").write_bytes(old_manifest)
    (target/name).write_bytes(old_installer)
    (target/"index.html").write_bytes(fetch(BASE))
    print("Verified and backed up signed manifest and installer:", OLD, digest(old_installer))


def verify():
    import time
    expected = json.loads((OUT/"expected-installer.json").read_text())
    last_error = None
    for _ in range(24):
        try:
            result = verify_once(VERSION, KEY)
            assert result["sha256"] == expected["sha256"] and result["installer_bytes"] == expected["size"]
            payload = json.loads(fetch(MANIFEST_URL))["payload"]
            assert payload["commit"] == LOCK["source_commit"]
            old = fetch(BASE + f"releases/{OLD}/SparkyLauncher-Setup-{OLD}.exe", timeout=90)
            assert digest(old) == LOCK["previous_installer_sha256"]
            print(json.dumps(result, indent=2))
            print("Previous version remains accessible:", OLD)
            return
        except Exception as exc:
            last_error = exc
            time.sleep(5)
    raise RuntimeError(f"Public release was not verified: {last_error}")


if __name__ == "__main__":
    {"prepare": prepare, "backup": backup, "verify": verify}[sys.argv[1]]()
