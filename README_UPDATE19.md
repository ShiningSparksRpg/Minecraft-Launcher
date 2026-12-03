# SPARKY LAUNCHER — Update 19 (Windows release preparation)

## Changes
- Added Inno Setup 6 script for per-user Windows installer (no administrator rights required).
- Improved build_windows.bat: persistent virtual environment, compile/test gates, PyInstaller EXE and optional ISCC installer.
- Java selection for game launch now prefers the exact major version required by the Minecraft generation (8/16/17/21), avoiding accidental use of a newer, potentially incompatible Java runtime. Explicit profile Java is accepted only when matching the required major.
- Added tests for Java major selection.

## Build on Windows 10/11
1. Install Python 3.12 x64. Optional: Inno Setup 6 (ISCC.exe on PATH).
2. Run build_windows.bat in the launcher folder.
3. The EXE is dist/SparkyLauncher.exe; optional installer is installer/SparkyLauncher-Setup-1.0.0-rc7.exe.
4. Test: first launch, install Vanilla, launch and exit, launch Fabric, save profile, restart, log in via Microsoft, verify logs, uninstall/reinstall.

## Not yet verified
- This package was created on Linux; Windows EXE/installer and live Minecraft launch were NOT executed.
- Live Sparky Monitoring API and Microsoft OAuth require external setup/validation.
- Installer is unsigned. Do not market as production-ready until signed and tested.
- The build currently depends on PyPI at build time. Pin and audit dependencies before release.
