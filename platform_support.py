import platform
import sys


def platform_id():
    # Android Python can report Linux; distinguish it before desktop Linux.
    if sys.platform == "android" or hasattr(sys, "getandroidapilevel"):
        return "android"
    systems = {
        "win32": "windows",
        "darwin": "macos",
        "linux": "linux",
        "ios": "ios",
    }
    return systems.get(sys.platform, "unsupported")


def architecture_id():
    machine = platform.machine().lower()

    if machine in ("amd64", "x86_64"):
        return "x64"

    if machine in ("arm64", "aarch64"):
        return "arm64"

    return machine


def supports_windows_updater():
    """Only Windows may use the existing EXE/PowerShell update channel."""
    return platform_id() == "windows"


def platform_info():
    return {
        "os": platform_id(),
        "arch": architecture_id(),
        "release": platform.release(),
    }


if __name__ == "__main__":
    print(platform_info())
