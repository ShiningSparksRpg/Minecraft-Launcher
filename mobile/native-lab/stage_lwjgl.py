"""Stage matching pinned Java/native LWJGL files for emulator-only testing."""
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

root = Path("candidate-work")
lock = json.loads(Path("mobile/native-lab/android-candidates.json").read_text())
report = json.loads(Path("candidate-audit/lwjgl-report.json").read_text())
audited = {entry["path"]: entry for entry in report["lwjgl"]}


def checked_file(path):
    item = next(x for x in lock["lwjgl"]["artifacts"] if x["path"] == path)
    src = root / path.replace("/", "_")
    data = src.read_bytes()
    if len(data) != item["bytes"]:
        raise ValueError("LWJGL archive length changed")
    if hashlib.sha1(("blob " + str(len(data)) + "\0").encode() + data).hexdigest() != item["gitBlob"]:
        raise ValueError("LWJGL archive identity changed")
    if hashlib.sha256(data).hexdigest() != audited[path]["sha256"] or audited[path]["errors"]:
        raise ValueError("LWJGL audit mismatch")
    return src


for version in ("3.3.3", "3.4.1"):
    aar_path = f"app_pojavlauncher/libs/lwjgl-{version}-natives-release.aar"
    jar_path = f"app_pojavlauncher/src/main/assets/components/lwjgl3/{version}/lwjgl.jar"
    aar = checked_file(aar_path)
    jar = checked_file(jar_path)
    dest = root / ("lwjgl-" + version)
    dest.mkdir(exist_ok=False)
    shutil.copyfile(jar, dest / "lwjgl.jar")
    natives = dest / "native"
    natives.mkdir()
    prefix = f"assets/components/lwjgl-{version}-natives/x86_64/"
    with zipfile.ZipFile(aar) as archive:
        for entry in archive.infolist():
            if not entry.filename.startswith(prefix) or not entry.filename.endswith(".so"):
                continue
            name = entry.filename[len(prefix):]
            if "/" in name or "\\" in name or not name.startswith("lib"):
                raise ValueError("Unexpected library name")
            info = audited[aar_path]["native_libraries"][entry.filename]
            data = archive.read(entry)
            if info["machine"] != 62 or not info["android_abi_path"] or hashlib.sha256(data).hexdigest() != info["sha256"]:
                raise ValueError("Unverified x86_64 native library")
            with (natives / name).open("xb") as out:
                out.write(data)
    if not (natives / "liblwjgl.so").is_file():
        raise ValueError("Missing LWJGL core native library")
    print("Staged matching LWJGL", version, "x86_64")
