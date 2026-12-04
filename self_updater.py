"""Windows hand-off for verified, in-place Sparky Launcher updates."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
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

$installer = {_ps_quote(installer_path)}
$executable = {_ps_quote(executable_path)}
$installDir = {_ps_quote(install_path)}
$log = Join-Path (Split-Path -Parent $installer) 'update.log'
$success = $false
try {{
    Add-Content -LiteralPath $log -Value ('Helper started: ' + (Get-Date))
    if (!(Test-Path -LiteralPath $installer -PathType Leaf)) {{
        throw 'Downloaded installer is missing'
    }}
    if (!(Test-Path -LiteralPath $installDir -PathType Container)) {{
        throw 'Launcher installation directory is missing'
    }}
    $deadline = (Get-Date).AddSeconds(90)
    while (Get-Process -Id $processIdToWait -ErrorAction SilentlyContinue) {{
        if ((Get-Date) -gt $deadline) {{ throw 'Launcher did not exit' }}
        Start-Sleep -Milliseconds 400
    }}
    $arguments = @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', ('/DIR="' + $installDir + '"'), ('/LOG="' + $log + '.installer.log"'))
    $result = Start-Process -FilePath $installer -ArgumentList $arguments -Wait -PassThru
    if ($result.ExitCode -ne 0) {{
        throw ('Installer exited with code ' + $result.ExitCode)
    }}
    if (!(Test-Path -LiteralPath $executable -PathType Leaf)) {{
        throw 'Installer exited successfully but SparkyLauncher.exe is missing'
    }}
    $success = $true
    Add-Content -LiteralPath $log -Value ('Installer completed successfully: ' + (Get-Date))
}} catch {{
    Add-Content -LiteralPath $log -Value (($_ | Out-String) + 'Update failed: ' + (Get-Date))
}} finally {{
    if (Test-Path -LiteralPath $executable -PathType Leaf) {{
        try {{
            Start-Process -FilePath $executable -WorkingDirectory $installDir
            Add-Content -LiteralPath $log -Value ('Launcher restarted: ' + (Get-Date))
        }}
        catch {{ Add-Content -LiteralPath $log -Value (($_ | Out-String) + 'Launcher restart failed') }}
    }} else {{
        Add-Content -LiteralPath $log -Value ('Launcher executable not found; restart skipped: ' + $executable)
    }}
    if ($success) {{ Remove-Item -LiteralPath $installer -Force -ErrorAction SilentlyContinue }}
    Add-Content -LiteralPath $log -Value ('Helper finished. Success=' + $success + ' at ' + (Get-Date))
}}
"""


def hand_off_to_installer(installer: str | Path, executable: str | Path,
                          install_dir: str | Path, process_id: int | None = None) -> Path:
    """Launch a detached Windows helper; caller should close the launcher immediately."""
    if os.name != "nt":
        raise OSError("Автообновление установщика доступно только в Windows")
    pid = process_id if process_id is not None else os.getpid()
    script = build_installer_handoff_script(installer, executable, install_dir, pid)
    folder = Path(tempfile.gettempdir()) / "SparkyLauncherUpdates"
    folder.mkdir(parents=True, exist_ok=True)
    log_path = folder / "update.log"
    handle, script_name = tempfile.mkstemp(prefix="sparky-update-", suffix=".ps1", dir=folder)

    def write_log(message: str) -> None:
        line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {message}\\n"
        destinations = [log_path]
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            persistent = Path(local_app_data) / "SparkyLauncher" / "logs" / "update-handoff.log"
            try:
                persistent.parent.mkdir(parents=True, exist_ok=True)
                destinations.append(persistent)
            except OSError:
                pass
        for destination in destinations:
            try:
                with destination.open("a", encoding="utf-8") as stream:
                    stream.write(line)
                    stream.flush()
                    os.fsync(stream.fileno())
            except OSError:
                continue

    try:
        write_log("Python handoff entered")
        write_log(f"Installer exists={Path(installer).is_file()}; executable={executable}; install_dir={install_dir}; pid={pid}")
        with os.fdopen(handle, "w", encoding="utf-8-sig", newline="\\n") as stream:
            stream.write(script)
            stream.flush()
            os.fsync(stream.fileno())
        powershell = shutil.which("powershell.exe") or shutil.which("powershell")
        if not powershell:
            raise FileNotFoundError("Windows PowerShell was not found")
        write_log(f"PowerShell resolved: {powershell}; script: {script_name}")
        with log_path.open("a", encoding="utf-8") as log_stream:
            log_stream.write("PowerShell output follows\\n")
            log_stream.flush()
            startupinfo = None
            if hasattr(subprocess, "STARTUPINFO"):
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                startupinfo.wShowWindow = getattr(subprocess, "SW_HIDE", 0)
            flags = (
                getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
                | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
            )
            process = subprocess.Popen(
                [powershell, "-NoLogo", "-NoProfile", "-NonInteractive",
                 "-ExecutionPolicy", "Bypass", "-File", script_name],
                stdin=subprocess.DEVNULL, stdout=log_stream,
                stderr=subprocess.STDOUT, close_fds=True,
                creationflags=flags, startupinfo=startupinfo,
            )
            write_log(f"PowerShell helper started; pid={process.pid}")
            log_stream.flush()
    except Exception as exc:
        write_log(f"HANDOFF ERROR: {type(exc).__name__}: {exc}")
        try:
            Path(script_name).unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return Path(script_name)
