"""Java runtime discovery and compatibility checks for Minecraft Java profiles."""
import os
import re
import shutil
import subprocess
from pathlib import Path


def java_candidates():
    """Return candidate Java executables without modifying the machine."""
    candidates = []
    java_home = os.environ.get('JAVA_HOME')
    if java_home:
        candidates.append(str(Path(java_home) / 'bin' / ('java.exe' if os.name == 'nt' else 'java')))
    path_java = shutil.which('java')
    if path_java:
        candidates.append(path_java)
    if os.name == 'nt':
        for root in (os.environ.get('ProgramFiles'), os.environ.get('ProgramFiles(x86)')):
            if not root:
                continue
            for vendor in ('Eclipse Adoptium', 'Microsoft', 'Java', 'Amazon Corretto', 'Zulu', 'BellSoft'):
                parent = Path(root) / vendor
                try:
                    if parent.is_dir():
                        for folder in sorted(parent.iterdir(), key=lambda p: p.name.casefold()):
                            candidates.append(str(folder / 'bin' / 'java.exe'))
                except OSError:
                    # An inaccessible vendor directory must not block Java discovery.
                    continue
    else:
        import sys
        roots = (
            (Path("/Library/Java/JavaVirtualMachines"), Path.home() / "Library/Java/JavaVirtualMachines")
            if sys.platform == "darwin" else
            (Path("/usr/lib/jvm"),) if sys.platform == "linux" else ()
        )
        for root in roots:
            try:
                for folder in sorted(root.iterdir(), key=lambda p: p.name.casefold()):
                    if sys.platform == "darwin":
                        candidates.append(str(folder / "Contents" / "Home" / "bin" / "java"))
                    else:
                        candidates.append(str(folder / "bin" / "java"))
            except OSError:
                continue
    return list(dict.fromkeys(candidates))


def java_major(executable):
    """Get major Java version; return None if Java cannot execute."""
    try:
        result = subprocess.run([executable, '-version'], capture_output=True, text=True, errors="replace",
                                timeout=8, check=False, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if result.returncode != 0:
            return None
        output = result.stderr + '\n' + result.stdout
        match = re.search(r'version\s+"(?:1\.)?(\d+)(?:[.\-+\"]|$)', output)
        return int(match.group(1)) if match else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def find_java(min_major=21, max_major=None):
    """Prefer a compatible Java runtime; never download executables implicitly."""
    for candidate in java_candidates():
        if Path(candidate).is_file() and (major := java_major(candidate)) is not None and major >= min_major and (max_major is None or major <= max_major):
            return candidate, major
    return None, None


def inspect_java(min_major=21):
    """Return a user-friendly diagnostic for the best discovered Java runtime."""
    candidates = java_candidates()
    found = []
    for candidate in candidates:
        if not Path(candidate).is_file():
            continue
        major = java_major(candidate)
        if major is not None:
            found.append((candidate, major))
    compatible = [(path, major) for path, major in found if major == min_major]
    if compatible:
        path, major = max(compatible, key=lambda item: item[1])
        return {"ok": True, "path": path, "major": major, "message": f"Java {major} готова к запуску."}
    if found:
        versions = ", ".join(str(major) for _, major in found)
        return {"ok": False, "path": found[0][0], "major": found[0][1],
                "message": f"Найдена Java {versions}, но Требуется Java {min_major}."}
    return {"ok": False, "path": None, "major": None,
            "message": f"Java {min_major} не найдена. Установите 64-битную Java {min_major} и перезапустите лаунчер."}


def required_java_for_version(version):
    """Fallback Java requirement for numbered Minecraft releases."""
    if not isinstance(version, str) or not re.fullmatch(r"1\.\d{1,2}(?:\.\d{1,3})?", version):
        raise ValueError("Неизвестная версия Minecraft.")
    parts = tuple(int(part) for part in version.split("."))
    if parts >= (1, 20, 5):
        return 21
    if parts >= (1, 18):
        return 17
    if parts >= (1, 17):
        return 16
    return 8
