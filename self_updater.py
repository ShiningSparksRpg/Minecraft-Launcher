"""Windows hand-off for verified, in-place Sparky Launcher updates."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from update_manager import download_verified_package


def download_launcher_installer(release: dict, allowed_hosts: set[str]) -> Path:
    """Download the signed-manifest installer after its SHA-256 and size are checked."""
    version = str(release.get("version", ""))
    if not version or any(ch not in "0123456789.-abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ" for ch in version):
        raise ValueError("Некорректная версия установщика")
    folder = Path(tempfile.gettempdir()) / "SparkyLauncherUpdates"
    folder.mkdir(parents=True, exist_ok=True)
    destination = folder / f"SparkyLauncher-Setup-{version}.exe"
    return download_verified_package(release, destination, allowed_hosts)


def _ps_quote(value: str | Path) -> str:
    """Quote a literal path as a PowerShell single-quoted string."""
    return "'" + str(value).replace("'", "''") + "'"


def build_installer_handoff_script(installer: str | Path, executable: str | Path,
                                   install_dir: str | Path, process_id: int) -> str:
    """Wait for the current process, run the signed installer in-place, then relaunch."""
    if isinstance(process_id, bool) or not isinstance(process_id, int) or process_id <= 0:
        raise ValueError("Некорректный идентификатор процесса")
    installer_path = Path(installer).resolve()
    executable_path = Path(executable).resolve()
    install_path = Path(install_dir).resolve()
    return f"""$ErrorActionPreference = 'Stop'
$processIdToWait = {process_id}
while (Get-Process -Id $processIdToWait -ErrorAction SilentlyContinue) {{
    Start-Sleep -Milliseconds 400
}}
$installer = {_ps_quote(installer_path)}
$executable = {_ps_quote(executable_path)}
$installDir = {_ps_quote(install_path)}
try {{
    $arguments = @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', ('/DIR="' + $installDir + '"'))
    $result = Start-Process -FilePath $installer -ArgumentList $arguments -Wait -PassThru
    if ($result.ExitCode -ne 0) {{
        throw ('Installer exited with code ' + $result.ExitCode)
    }}
}} catch {{
    Write-Error $_
}} finally {{
    if (Test-Path -LiteralPath $executable) {{
        Start-Process -FilePath $executable
    }}
    Remove-Item -LiteralPath $installer -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $PSCommandPath -Force -ErrorAction SilentlyContinue
}}
"""


def hand_off_to_installer(installer: str | Path, executable: str | Path,
                          install_dir: str | Path, process_id: int | None = None) -> Path:
    """Launch a detached Windows helper; caller should close the launcher immediately."""
    if os.name != "nt":
        raise OSError("Автообновление установщика доступно только в Windows")
    pid = process_id if process_id is not None else os.getpid()
    script = build_installer_handoff_script(installer, executable, install_dir, pid)
    handle, script_name = tempfile.mkstemp(prefix="sparky-update-", suffix=".ps1")
    try:
        with os.fdopen(handle, "w", encoding="utf-8-sig", newline="\r\n") as stream:
            stream.write(script)
        flags = getattr(subprocess, "DETACHED_PROCESS", 0x00000008) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
        subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", script_name],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            close_fds=True, creationflags=flags,
        )
    except Exception:
        try:
            Path(script_name).unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return Path(script_name)
