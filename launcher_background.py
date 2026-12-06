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


def _soft_edge(edge, width):
    """Continue an edge into ambient colour without stretching visible details."""
    size = (width, edge.height)
    sharp = edge.resize(size)
    soft = edge.filter(ImageFilter.GaussianBlur(max(10, edge.height / 26))).resize(size)
    ramp_width = max(1, min(52, width))
    ramp = Image.linear_gradient("L").rotate(90, expand=True).resize((ramp_width, edge.height))
    blend = Image.new("L", size, 255)
    blend.paste(ramp, (0, 0))
    return Image.composite(soft, sharp, blend)


def _fit_branded_window(source, size):
    """Align the original mascot with the free Home panel, not the ranking."""
    width, height = size
    scale = max(width / source.width, height / source.height)
    scaled_w = max(width, round(source.width * scale))
    scaled_h = max(height, round(source.height * scale))
    artwork = source.resize((scaled_w, scaled_h), Image.Resampling.LANCZOS)

    # Home: 184px sidebar, approximately 62/38 hero and rating columns.
    # The art's mascot is right of center, around (0.735, 0.59).
    workspace = max(1, width - 224)
    hero_share = 0.62 if workspace >= 700 else 1.0
    destination_x = min(width * 0.70, 204 + workspace * hero_share / 2)
    destination_y = height * 0.42
    left = max(0, min(scaled_w - round(width * 0.63),
                      round(scaled_w * 0.735 - destination_x)))
    top = max(0, min(scaled_h - round(height * 0.79),
                     round(scaled_h * 0.59 - destination_y)))

    right = min(scaled_w, left + width)
    bottom = min(scaled_h, top + height)
    visible = artwork.crop((left, top, right, bottom))

    # Continue the ice/sky edge behind the ranking and launch surfaces rather
    # than duplicating the mascot or stretching the illustration itself.
    result = Image.new("RGB", size)
    result.paste(visible, (0, 0))
    if visible.width < width:
        edge = visible.crop((visible.width - 1, 0, visible.width, visible.height))
        result.paste(_soft_edge(edge, width - visible.width), (visible.width, 0))
    if visible.height < height:
        edge = result.crop((0, visible.height - 1, width, visible.height)).transpose(Image.Transpose.TRANSPOSE)
        lower = _soft_edge(edge, height - visible.height).transpose(Image.Transpose.TRANSPOSE)
        result.paste(lower, (0, visible.height))
    return result


def render_full_window_art(source, size, branded=True):
    """Cover the window once so all composited panels share the same scene."""
    if branded:
        fitted = _fit_branded_window(source, size)
    else:
        fitted = ImageOps.fit(source, size, Image.Resampling.LANCZOS, centering=(0.50, 0.50))
    radius = min(3.0, max(1.0, min(size) / 300))
    return fitted.filter(ImageFilter.GaussianBlur(radius))
