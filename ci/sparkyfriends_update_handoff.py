"""Exercise real PowerShell handoff and reinstall on an isolated Windows CI runner."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import time
from self_updater import hand_off_to_installer

def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()

def exercise_handoff(installer, expected):
    installer = installer.resolve()
    expected = expected.resolve()
    installed=Path(os.environ["LOCALAPPDATA"])/"Programs"/"SparkyLauncher"/"SparkyLauncher.exe"
    if not installed.is_file():
        raise RuntimeError("Initial install missing")
    log=installer.parent/"update-powershell.log"
    log.unlink(missing_ok=True)
    # A disposable process simulates the exiting application. The actual
    # production helper waits for it, executes the installer and relaunches.
    sentinel=subprocess.Popen([sys.executable,"-c","import time; time.sleep(120)"])
    try:
        hand_off_to_installer(installer,installed,installed.parent,process_id=sentinel.pid)
        sentinel.terminate()
        sentinel.wait(timeout=10)
        deadline=time.monotonic()+120
        while time.monotonic()<deadline:
            data=log.read_text(encoding="utf-8-sig",errors="replace") if log.exists() else ""
            if "Helper finished." in data:
                if "Success=True" not in data or "Launcher restarted:" not in data:
                    raise RuntimeError(data)
                if digest(installed)!=digest(expected):
                    raise RuntimeError("Installed executable hash mismatch")
                print("Actual installer handoff and relaunch verified")
                return
            time.sleep(.5)
        raise TimeoutError("Update helper did not finish")
    finally:
        if sentinel.poll() is None:
            sentinel.kill()
            sentinel.wait()

if __name__=="__main__":
    exercise_handoff(Path(sys.argv[1]), Path(sys.argv[2]))
