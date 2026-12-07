#!/usr/bin/env python3
"""Package immutable bytes from the verified 1.0.26 QA archive for the isolated watcher."""
import hashlib
import json
from pathlib import Path
import shutil
import stat
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

FILES = {"dist/SparkyLauncher.exe": "SparkyLauncher.exe",
         "installer/SparkyLauncher-Setup-1.0.26.exe": "SparkyLauncher-Setup-1.0.26.exe"}
MAX_FILE = 150 * 1024 * 1024
MAX_BUNDLE = 180 * 1024 * 1024
QA_COMMIT = "5b9b37487bc61ba1a78f3da0e3668387379c2ace"
QA_RUN = "47772154075"

def build(source, destination):
    if source.resolve() == destination.resolve() or destination.exists():
        raise ValueError("Use a new bundle destination")
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        work = Path(tmp)
        with ZipFile(source) as archive:
            members = archive.infolist()
            if len(members) != len(FILES) or {i.filename for i in members} != set(FILES):
                raise ValueError("Unexpected QA archive file set")
            for info in members:
                kind = stat.S_IFMT(info.external_attr >> 16)
                if kind not in {0, stat.S_IFREG} or not 1 <= info.file_size <= MAX_FILE:
                    raise ValueError("Invalid archive member")
                with archive.open(info) as inp, (work / FILES[info.filename]).open("xb") as out:
                    shutil.copyfileobj(inp, out)
        checksums = []
        for name in sorted(FILES.values()):
            with (work / name).open("rb") as stream:
                checksums.append(f"{hashlib.file_digest(stream, 'sha256').hexdigest()}  {name}\n")
        bundle = work / "bundle.zip"
        with ZipFile(bundle, "x", ZIP_DEFLATED) as out:
            for name in sorted(FILES.values()):
                out.write(work / name, name)
            out.writestr("SHA256SUMS", "".join(checksums))
            out.writestr("release-meta.json", json.dumps({"version": "1.0.26", "commit": QA_COMMIT, "run_id": QA_RUN}))
        if bundle.stat().st_size > MAX_BUNDLE:
            raise ValueError("Bundle would exceed the secured watcher limit")
        bundle.rename(destination)

if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))
