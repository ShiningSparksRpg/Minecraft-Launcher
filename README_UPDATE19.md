# SPARKY LAUNCHER — Update 19 (Windows release preparation)

## Changes
- Added Inno Setup 6 script for per-user Windows installer (no administrator rights required).
- Improved build_windows.bat: persistent virtual environment, compile/test gates, PyInstaller EXE and optional ISCC installer.
- Java selection for game launch now prefers the exact major version required by the Minecraft generation (8/16/17/21), avoiding accidental use of a newer, potentially incompatible Java runtime. Explicit profile Java is accepted only when matching the required major.
- Added tests for Java major selection.

## Build on Windows 10/11
1. Install Python 3.12 x64. Optional: Inno Setup 6 (ISCC.exe on PATH).
2. Run build_windows.bat in the launcher folder.
3. The EXE is dist/SparkyLauncher.exe; installer is installer/SparkyLauncher-Setup-1.0.2.exe.
4. Test: first launch, install Vanilla, launch and exit, launch Fabric, save profile, restart, log in via Microsoft, verify logs, uninstall/reinstall.

## Windows CI verification (2026-12-04)
- GitHub Actions passed on Windows x64 for Sparky Launcher v. 1.0.2.
- Python syntax check and all 227 automated tests passed.
- PyInstaller EXE and Inno Setup installer built successfully.
- Installer smoke test verified silent installation, executable hash equality, and silent uninstallation.
- Verified artifacts are available from the successful workflow run: https://github.com/ShiningSparksRpg/Minecraft-Launcher/actions/runs/47307857086
- A subsequent CI workflow update upgrades checkout, setup-python, and upload-artifact actions; that workflow is being validated separately.
- Live Sparky Monitoring API and Microsoft OAuth require external setup/validation.
- The installer is not Authenticode-signed; the release manifest and package are protected by the launcher's Ed25519 publisher signature and SHA-256 verification.
- The build currently depends on PyPI at build time. Pin and audit dependencies before release.
