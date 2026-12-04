"""Materialize only contained links from an already hash-verified JRE.
Used for adb staging only; never installs or approves a runtime for distribution.
"""
import argparse
from pathlib import Path
import shutil
import stat


def stage_runtime(source, destination):
    root = Path(source).resolve(strict=True)
    target = Path(destination).absolute()
    if not root.is_dir():
        raise ValueError("Expected JRE directory")
    if target.resolve().is_relative_to(root):
        raise ValueError("Staging directory cannot be inside source")
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    count = 0
    size = 0

    def copy_node(node, output, ancestors):
        nonlocal count, size
        resolved = node.resolve(strict=True)
        if not resolved.is_relative_to(root):
            raise ValueError("Runtime link escapes verified root")
        if resolved in ancestors:
            raise ValueError("Runtime directory link cycle")
        count += 1
        if count > 40000:
            raise ValueError("Too many staged entries")
        mode = resolved.stat().st_mode
        if stat.S_ISDIR(mode):
            output.mkdir()
            for child in sorted(resolved.iterdir()):
                copy_node(child, output / child.name, ancestors | {resolved})
        elif stat.S_ISREG(mode):
            size += resolved.stat().st_size
            if size > 1024**3:
                raise ValueError("Runtime staging size limit exceeded")
            shutil.copyfile(resolved, output)
            output.chmod(0o755 if mode & 0o111 else 0o644)
        else:
            raise ValueError("Unexpected special file in runtime")

    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        copy_node(root, target, set())
        if not (target / "bin/java").is_file() or not (target / "lib/server/libjvm.so").is_file():
            raise ValueError("Staged JRE is missing Java or libjvm")
    except Exception:
        if target.is_dir() and not target.is_symlink():
            shutil.rmtree(target)
        raise
    print(f"Staged {count} entries / {size} bytes without symbolic links")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source")
    parser.add_argument("destination")
    args = parser.parse_args()
    stage_runtime(args.source, args.destination)
