@echo off
setlocal EnableExtensions
cd /d "%~dp0"
where py >nul 2>nul || (echo ERROR: Install Python 3.12 x64 from python.org & exit /b 1)
py -3.12 -c "import sys; assert sys.maxsize > 2**32, '64-bit Python required'" || exit /b 1
if not exist .venv\Scripts\python.exe py -3.12 -m venv .venv || exit /b 1
.venv\Scripts\python -m pip install --upgrade pip || exit /b 1
.venv\Scripts\python -m pip install -r requirements.txt "pyinstaller>=6.0,<7" || exit /b 1
.venv\Scripts\python -m compileall -q . || exit /b 1
.venv\Scripts\python -m unittest discover -s tests -v || exit /b 1
.venv\Scripts\python -m PyInstaller --noconfirm --clean --onefile --windowed --name SparkyLauncher --icon icon.ico --add-data "default_bg.png;." --add-data "icon.ico;." --collect-all customtkinter --collect-all minecraft_launcher_lib --collect-all mcstatus --collect-all keyring --collect-all cryptography --hidden-import=PIL._tkinter_finder --hidden-import=keyring.backends.Windows main.py || exit /b 1
if not exist dist\SparkyLauncher.exe (echo ERROR: EXE missing & exit /b 1)
echo EXE ready: dist\SparkyLauncher.exe
where ISCC >nul 2>nul
if errorlevel 1 (
  echo Inno Setup 6 compiler ISCC not on PATH. EXE built; installer skipped.
) else (
  for /f "delims=" %%V in ('".venv\Scripts\python" -c "from config import APP_VERSION; print(APP_VERSION)"') do set "APP_VERSION=%%V"
  if not defined APP_VERSION (echo ERROR: Cannot read APP_VERSION ^& exit /b 1)
  ISCC /DMyAppVersion=%APP_VERSION% windows_installer.iss || exit /b 1
  echo Installer ready in installer\
)
echo IMPORTANT: Test on real Windows 10 and 11 before publishing.
exit /b 0
