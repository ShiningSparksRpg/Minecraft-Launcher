from pathlib import Path
from unittest.mock import patch
import pytest
from tools import package_native as native


def test_linux_desktop_integration(tmp_path):
    desktop = native.desktop_files(tmp_path)
    assert 'Exec=/opt/sparky-launcher/SparkyLauncher\n' in desktop.read_text()
    assert (tmp_path / 'usr/share/icons/hicolor/96x96/apps/sparky-launcher.png').read_bytes() == (native.ROOT / 'assets/desktop/brand.png').read_bytes()
    metadata = (tmp_path / 'DEBIAN/control').read_text()
    assert 'Architecture: amd64\n' in metadata
    assert 'Version: ' + native.version() + '\n' in metadata


def test_package_checks_deb_after_extraction(tmp_path, monkeypatch):
    stage = tmp_path / "stage"
    (tmp_path / "dist/SparkyLauncher").mkdir(parents=True)
    (tmp_path / "assets/desktop").mkdir(parents=True)
    (tmp_path / "assets/desktop/brand.png").write_bytes(b"fixture")
    (tmp_path / "config.py").write_text('APP_VERSION = "1.2.3"')
    monkeypatch.setattr(native, "ROOT", tmp_path)
    commands = []
    with patch.object(native.sys, "platform", "linux"), patch.object(native, "run", lambda *args: commands.append(args)):
        native.package("linux-x64", stage)
    assert ("dpkg-deb", "--extract", str(tmp_path / "packages/SparkyLauncher-1.2.3-linux-x64.deb"), stage / "verify") in commands
    assert ("xvfb-run", "-a", stage / "verify/opt/sparky-launcher/SparkyLauncher", "--qa-match") in commands


@pytest.mark.parametrize('arch,expected', [('arm64','arm64'), ('x64','x86_64')])
def test_macos_package_detaches_on_check_failure(tmp_path, monkeypatch, arch, expected):
    (tmp_path / 'config.py').write_text('APP_VERSION = "1.2.3"')
    monkeypatch.setattr(native, "ROOT", tmp_path)
    commands = []
    def check(*args):
        commands.append(args)
        if args[-1] == '--qa-match':
            raise RuntimeError("failed smoke test")
    with patch.object(native.sys, "platform", "darwin"), patch.object(native, "run", check), patch.object(Path, "symlink_to"):
        with pytest.raises(RuntimeError, match="failed smoke test"):
            native.package("macos-"+arch, tmp_path)
    assert any(cmd[0]=='lipo' and __import__('pathlib').Path(cmd[1]).as_posix().endswith('/Contents/MacOS/SparkyLauncher') and cmd[2:]==('-verify_arch',expected) for cmd in commands)
    assert commands[-1]==('hdiutil','detach',tmp_path/'mounted')

