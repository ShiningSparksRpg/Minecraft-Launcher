"""Small, cancellable navigation transitions for native launcher pages."""
import sys

FRAME_MS = 17
FRAME_COUNT = 8


def system_allows_motion():
    """Respect Windows' Animation effects setting; default to no motion if unknown."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        enabled = ctypes.c_int()
        return bool(ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(enabled), 0)
                    and enabled.value)
    except (AttributeError, OSError):
        return False


def navigation_frame(index, start="#E5F5FF", end="#C8E8FA"):
    """Return easing for a slight panel entrance and the active navigation tint."""
    t = min(1.0, max(0.0, index / FRAME_COUNT))
    eased = 1 - (1 - t) ** 3
    rgb = [
        round(int(start[i:i+2], 16) * (1 - eased) + int(end[i:i+2], 16) * eased)
        for i in (1, 3, 5)
    ]
    return round(8 * (1 - eased)), "#" + "".join(f"{channel:02X}" for channel in rgb)
