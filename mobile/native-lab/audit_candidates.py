"""Inspect pinned third-party Android runtime candidates, never package them in APKs."""
import argparse
import hashlib
import json
import pathlib
import struct
import tarfile
import urllib.request
import zipfile

ROOT = pathlib.Path(__file__).parent
LOCK = json.loads((ROOT / "android-candidates.json").read_text())
OUT = pathlib.Path("candidate-audit")
OUT.mkdir(exist_ok=True)
WORK = pathlib.Path("candidate-work")
WORK.mkdir(exist_ok=True)
MACHINES = {"arm64-v8a": 183, "x86_64": 62}


def download(url, target, size):
    assert url.startswith(("https://github.com/", "https://raw.githubusercontent.com/"))
    received = 0
    with urllib.request.urlopen(url, timeout=60) as response, target.open("wb") as file:
        while chunk := response.read(1024 * 1024):
            received += len(chunk)
            if received > size:
                raise ValueError("Unexpected download size")
            file.write(chunk)
    if received != size:
        raise ValueError("Truncated download")


def elf(data, machine):
    if data[:6] != b"\x7fELF\x02\x01" or len(data) < 64:
        raise ValueError("Expected 64-bit little-endian ELF")
    if struct.unpack_from("<H", data, 18)[0] != machine:
        raise ValueError("Wrong ELF architecture")
    off = struct.unpack_from("<Q", data, 32)[0]
    entsize, count = struct.unpack_from("<HH", data, 54)
    if entsize < 56 or count > 2048 or off + entsize * count > len(data):
        raise ValueError("Invalid program header table")
    aligns = [struct.unpack_from("<Q", data, off + n * entsize + 48)[0]
              for n in range(count) if struct.unpack_from("<I", data, off+n*entsize)[0] == 1]
    if not aligns:
        raise ValueError("No ELF load segments")
    return {"machine": machine, "minimum_load_alignment": min(aligns),
            "sha256": hashlib.sha256(data).hexdigest(),
            "aligned_16k": all(n >= 16384 for n in aligns)}


def extract_runtime(archive, target):
    target.mkdir(exist_ok=False)
    with tarfile.open(archive, "r:xz") as tar:
        members = []
        total = 0
        for member in tar:
            path = pathlib.PurePosixPath(member.name)
            if path.is_absolute() or ".." in path.parts or "\\" in member.name:
                raise ValueError("Unsafe archive path")
            if not (member.isfile() or member.isdir() or member.issym() or member.islnk()):
                raise ValueError("Unsupported archive member")
            total += member.size
            members.append(member)
            if len(members) > 40000 or total > 1024**3:
                raise ValueError("Archive exceeds extraction budget")
        # Python 3.12+ data filter rejects external links and special files.
        tar.extractall(target, members=members, filter="data")
    roots = [p.parent for p in target.rglob("release") if p.is_file()]
    roots = [p for p in roots if (p / "lib" / "server" / "libjvm.so").is_file()]
    if len(roots) != 1:
        raise ValueError("Expected exactly one recognizable JRE root")
    return roots[0]


def audit_runtime():
    report = {"status": LOCK["status"], "runtime": {}}
    for asset in LOCK["runtime"]["assets"]:
        abi = asset["abi"]
        target = WORK / asset["name"]
        url = ("https://github.com/" + LOCK["runtime"]["repository"] + "/releases/download/"
               + LOCK["runtime"]["release"] + "/" + asset["name"])
        download(url, target, asset["bytes"])
        with target.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != asset["sha256"]:
                raise ValueError("Runtime release hash mismatch")
        jre = extract_runtime(target, WORK / abi)
        release = (jre / "release").read_text(encoding="utf-8")
        if not any(line.startswith('JAVA_VERSION="21') for line in release.splitlines()):
            raise ValueError("Not Java 21")
        libs = {}
        for library in jre.rglob("*.so"):
            if library.is_file() and not library.is_symlink():
                libs[str(library.relative_to(jre))] = elf(library.read_bytes(), MACHINES[abi])
        executable = jre / "bin" / "java"
        report["runtime"][abi] = {
            "release": release[:12000], "root": str(jre), "java_executable": executable.is_file(),
            "libraries": libs, "all_libraries_aligned_16k": all(v["aligned_16k"] for v in libs.values())}
        (OUT / "runtime-report.json").write_text(json.dumps(report, indent=2))
        print(abi, "verified runtime", len(libs), "native libraries; 16 KiB:",
              report["runtime"][abi]["all_libraries_aligned_16k"])
        if abi == "x86_64":
            (OUT / "emulator-jre-path.txt").write_text(str(jre))


def audit_lwjgl():
    report = {"status": LOCK["status"], "lwjgl": []}
    failures = []
    for artifact in LOCK["lwjgl"]["artifacts"]:
        path = artifact["path"]
        target = WORK / path.replace("/", "_")
        url = ("https://raw.githubusercontent.com/" + LOCK["lwjgl"]["repository"] + "/"
               + LOCK["lwjgl"]["commit"] + "/" + path)
        download(url, target, artifact["bytes"])
        data = target.read_bytes()
        blob = hashlib.sha1(("blob " + str(len(data)) + "\0").encode() + data).hexdigest()
        if blob != artifact["gitBlob"]:
            raise ValueError("LWJGL git blob identity mismatch")
        item = {"path": path, "sha256": hashlib.sha256(data).hexdigest(),
                "native_libraries": {}, "native_entries": [], "other_elf": [],
                "version_class": False, "errors": []}
        with zipfile.ZipFile(target) as archive:
            entries = archive.infolist()
            if len(entries) > 10000 or sum(i.file_size for i in entries) > 512*1024**2:
                raise ValueError("LWJGL archive exceeds budget")
            item["version_class"] = "org/lwjgl/Version.class" in archive.namelist()
            item["entry_sample"] = archive.namelist()[:100]
            for entry in entries:
                if entry.is_dir() or not entry.filename.endswith(".so"):
                    continue
                item["native_entries"].append(entry.filename)
                data = archive.read(entry)
                if len(data) < 64 or data[:6] != b"\x7fELF\x02\x01":
                    item["other_elf"].append(entry.filename)
                    continue
                machine = struct.unpack_from("<H", data, 18)[0]
                abi = next((name for name, value in MACHINES.items() if value == machine), None)
                if abi is None:
                    item["other_elf"].append(entry.filename)
                    continue
                parts = pathlib.PurePosixPath(entry.filename).parts
                # Accept conventional AAR/Prefab or Android-identified paths.
                # Architecture alone does not establish Android compatibility.
                android_path = any(part in (abi, "android." + abi, "android-" + abi)
                                   for part in parts[:-1])
                info = elf(data, machine)
                info["android_abi_path"] = android_path
                item["native_libraries"][entry.filename] = info
            if path.endswith(".aar") and not any(
                    v["android_abi_path"] for v in item["native_libraries"].values()):
                item["errors"].append("No supported native libraries in recognized Android ABI paths")
            if path.endswith(".jar") and not item["version_class"]:
                item["errors"].append("Missing LWJGL version class")
        report["lwjgl"].append(item)
        (OUT / "lwjgl-report.json").write_text(json.dumps(report, indent=2))
        print("verified git blob:", path)
        print("native entries:", json.dumps(item["native_entries"]))
        print("archive sample:", json.dumps(item["entry_sample"]))
        failures.extend(path + ": " + error for error in item["errors"])
    if failures:
        raise ValueError("; ".join(failures))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("component", choices=("runtime", "lwjgl"))
    args = parser.parse_args()
    if args.component == "runtime":
        audit_runtime()
    else:
        audit_lwjgl()
