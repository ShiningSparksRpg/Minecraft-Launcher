"""The Home tab artwork is separate from controls and server cards."""
import sys

from PIL import Image, ImageFilter, ImageOps

WINDOWS_ARTWORK = "sparky_launcher_bg.png"
LEGACY_ARTWORK = "default_bg.png"


def load_launcher_background(custom_path, resource_path, *, platform=None):
    """Return artwork and whether the Windows default visual treatment applies."""
    windows = (sys.platform if platform is None else platform) == "win32"
    candidates = []
    if custom_path:
        candidates.append((custom_path, False))
    if windows:
        candidates.append((resource_path(WINDOWS_ARTWORK), True))
    candidates.append((resource_path(LEGACY_ARTWORK), False))
    for path, branded in candidates:
        try:
            with Image.open(path) as image:
                return ImageOps.exif_transpose(image).convert("RGB"), branded
        except (OSError, ValueError, Image.DecompressionBombError):
            continue
    return None, False


def render_launcher_background(source, size, *, branded):
    if not branded:
        return ImageOps.contain(source, size, Image.Resampling.LANCZOS)
    # Cover the artwork panel, without stretching, then blur in display pixels.
    # Filtering only this bitmap leaves Tk widgets and text unaffected.
    # Sparky sits on the right of this wide illustration. Keep the mascot and
    # ice platform in view when the responsive Home pane is narrow.
    fitted = ImageOps.fit(source, size, Image.Resampling.LANCZOS, centering=(0.88, 0.60))
    radius = min(3.2, max(1.0, min(size) / 180))
    return fitted.filter(ImageFilter.GaussianBlur(radius))


def render_full_window_art(source, size, branded=True):
    """Cover the window once so all composited panels share the same scene."""
    focal_point = (0.88, 0.60) if branded else (0.50, 0.50)
    fitted = ImageOps.fit(source, size, Image.Resampling.LANCZOS, centering=focal_point)
    radius = min(3.0, max(1.0, min(size) / 300))
    return fitted.filter(ImageFilter.GaussianBlur(radius))
