"""Exercise the launcher upgrade from the current public version on a disposable runner."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from ci.sparkyfriends_update_handoff import digest, exercise_handoff
from deployment.release_request import load_request
from deployment.verify_public_release import BASE, fetch


def check_upgrade(version: str, candidate: Path) -> None:
    if sys.platform != "win32" or os.environ.get("GITHUB_ACTIONS") != "true":
        raise RuntimeError("Run installed launcher tests on a disposable GitHub Windows runner")

    request = load_request(Path("deployment/requests") / f"promote-{version}.json", candidate_only=True)
    baseline = request["baseline"]
    baseline_version = baseline["version"]
    candidate_exe = candidate / "SparkyLauncher.exe"
    candidate_setup = candidate / f"SparkyLauncher-Setup-{version}.exe"
    if digest(candidate_exe) != request["exe_sha256"] or digest(candidate_setup) != request["installer_sha256"]:
        raise RuntimeError("Candidate bytes differ from the request")

    installed = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "SparkyLauncher" / "SparkyLauncher.exe"
    if installed.exists():
        raise RuntimeError("Windows QA requires a clean runner")

    with tempfile.TemporaryDirectory(prefix="sparky-baseline-") as directory:
        installer = Path(directory) / f"SparkyLauncher-Setup-{baseline_version}.exe"
        installer.write_bytes(fetch(f"{BASE}releases/{baseline_version}/{installer.name}", timeout=90))
        if digest(installer) != baseline["installer_sha256"]:
            raise RuntimeError("Baseline installer bytes differ from the request")
        subprocess.run(
            [str(installer), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"],
            check=True, timeout=180,
        )

    if digest(installed) != baseline["exe_sha256"]:
        raise RuntimeError("Installed baseline bytes differ from the request")
    try:
        exercise_handoff(candidate_setup, candidate_exe)
    finally:
        subprocess.run(["taskkill", "/F", "/IM", "SparkyLauncher.exe"], capture_output=True, timeout=15)

    if digest(installed) != request["exe_sha256"]:
        raise RuntimeError("Upgraded executable bytes differ from the request")
    for flag in ("--qa-friends", "--qa-sparky-ui"):
        subprocess.run([str(installed), flag], check=True, timeout=90)


if __name__ == "__main__":
    check_upgrade(sys.argv[1], Path(sys.argv[2]))
