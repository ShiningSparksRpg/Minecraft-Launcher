import platform
import sys


def platform_id():
    systems = {
        "win32": "windows",
        "darwin": "macos",
        "linux": "linux",
    }
    return systems.get(sys.platform, "unsupported")


def architecture_id():
    machine = platform.machine().lower()

    if machine in ("amd64", "x86_64"):
        return "x64"

    if machine in ("arm64", "aarch64"):
        return "arm64"

    return machine


def platform_info():
    return {
        "os": platform_id(),
        "arch": architecture_id(),
        "release": platform.release(),
    }


if __name__ == "__main__":
    print(platform_info())
