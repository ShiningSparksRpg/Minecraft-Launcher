"""Stage native QA artifacts. Never sign, upload, publish or install."""
from pathlib import Path
import argparse
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def version():
    value = re.search(r'^APP_VERSION = "([0-9]+\.[0-9]+\.[0-9]+)"$', (ROOT / 'config.py').read_text(encoding='utf8'), re.M)
    if not value:
        raise ValueError('No numeric version')
    return value[1]


def desktop_files(stage):
    desktop = stage / 'usr/share/applications/sparky-launcher.desktop'
    desktop.parent.mkdir(parents=True)
    desktop.write_text("""[Desktop Entry]
Type=Application
Name=Sparky Launcher
Exec=/opt/sparky-launcher/SparkyLauncher
Icon=sparky-launcher
Categories=Game;
Terminal=false
""", encoding='utf8', newline='\n')
    icons = stage / 'usr/share/icons/hicolor/96x96/apps'
    icons.mkdir(parents=True)
    shutil.copyfile(ROOT / 'assets/desktop/brand.png', icons / 'sparky-launcher.png')
    control = stage / 'DEBIAN/control'
    control.parent.mkdir()
    control.write_text(f"""Package: sparky-launcher
Version: {version()}
Architecture: amd64
Section: games
Priority: optional
Maintainer: Sparky Project
Homepage: https://sparky-project.online/
Depends: libc6 (>= 2.35), libx11-6, libxext6, libxft2, libxrender1, libsecret-1-0, libportaudio2, xdg-utils, libxcb-cursor0, libxkbcommon-x11-0, libnss3, libxcomposite1, libxdamage1, libxrandr2, libgbm1, libasound2, libxtst6, libgl1, libegl1, libva-drm2, libva2, libpulse0, libx11-xcb1, libxcb-icccm4, libxcb-keysyms1, libxcb-image0, libxcb-render-util0, libxcb-shape0, libxss1, libatk-bridge2.0-0, libcups2
Description: Sparky Launcher for Minecraft Java Edition
""", encoding='utf8', newline='\n')
    return desktop


def run(*args):
    subprocess.run(args, check=True, cwd=ROOT)


def package(target, stage):
    out = ROOT / 'packages'
    out.mkdir(exist_ok=True)
    stem = out / f'SparkyLauncher-{version()}-{target}'
    dist = ROOT / 'dist'
    if target == 'linux-x64':
        if sys.platform != 'linux':
            raise RuntimeError('Linux required')
        root = stage / 'pkg'
        run('desktop-file-validate', desktop_files(root))
        shutil.copytree(dist / 'SparkyLauncher', root / 'opt/sparky-launcher', symlinks=True)
        deb = str(stem)+'.deb'
        run('dpkg-deb', '--root-owner-group', '--build', root, deb)
        run('dpkg-deb', '--info', deb)
        run('dpkg-deb', '--extract', deb, stage / 'verify')
        run('xvfb-run', '-a', stage / 'verify/opt/sparky-launcher/SparkyLauncher', '--qa-match')
        run('tar', '-czf', str(stem)+'.tar.gz', '-C', dist, 'SparkyLauncher')
    else:
        if sys.platform != 'darwin' or target not in ('macos-arm64','macos-x64'):
            raise RuntimeError('macOS required')
        source = stage / 'volume'
        source.mkdir()
        bundle = 'SparkyLauncher.app'
        run('ditto', dist / bundle, source / bundle)
        (source / 'Applications').symlink_to('/Applications')
        dmg = str(stem)+'.dmg'
        run('hdiutil', 'create', '-volname', 'Sparky Launcher', '-srcfolder', source, '-format', 'UDZO', dmg)
        run('hdiutil', 'verify', dmg)
        mount = stage / 'mounted'
        mount.mkdir()
        run('hdiutil', 'attach', '-readonly', '-nobrowse', '-mountpoint', mount, dmg)
        try:
            executable = mount / bundle / 'Contents/MacOS/SparkyLauncher'
            run('lipo', executable, '-verify_arch', 'arm64' if target=='macos-arm64' else 'x86_64')
            run(executable, '--qa-match')
        finally:
            run('hdiutil', 'detach', mount)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('target', choices=['linux-x64','macos-arm64','macos-x64'])
    with tempfile.TemporaryDirectory(prefix='sparky-native-') as tmp:
        package(parser.parse_args().target, Path(tmp))
