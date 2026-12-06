"""Paint aligned crops of one wallpaper behind native launcher widgets."""
import tkinter as tk

from PIL import Image, ImageDraw, ImageTk

from launcher_background import load_launcher_background, render_full_window_art


def tint_surface(crop, color, opacity, radius=0, bounds=None):
    """Composite a soft rounded panel without breaking the continuous wallpaper."""
    tinted = Image.blend(crop, Image.new("RGB", crop.size, color), opacity)
    if radius <= 0:
        return tinted
    background = Image.blend(crop, Image.new("RGB", crop.size, "#EAF7FF"), 0.25)
    scale = 2
    mask = Image.new("L", (crop.width * scale, crop.height * scale))
    panel = bounds or (0, 0, crop.width - 1, crop.height - 1)
    ImageDraw.Draw(mask).rounded_rectangle(tuple(v * scale for v in panel), radius=radius * scale, fill=255)
    return Image.composite(tinted, background, mask.resize(crop.size, Image.Resampling.LANCZOS))


class WindowWallpaper:
    """Place wallpaper-only layers that do not participate in widget layout."""

    def __init__(self, window, resolver, custom_path=None):
        self.window = window
        self.resolver = resolver
        self.layers = []
        self.pending = None
        self.cached_size = None
        self.generation = 0
        window.bind("<Configure>", self.schedule, add="+")
        self.reload(custom_path)

    def reload(self, custom_path):
        self.source, self.branded = load_launcher_background(custom_path, self.resolver, platform="win32")
        self.cached_size = None
        self.schedule()

    def add(self, parent, tint, opacity, *, radius=0):
        # Created before foreground widgets so it stays behind them. "place"
        # does not consume any rows/columns or change a scroll frame's extent.
        label = tk.Label(parent, bg=tint, bd=0, highlightthickness=0, takefocus=0)
        label.place(x=0, y=0, relwidth=1, relheight=1)
        label.wallpaper_radius = radius
        self.layers.append((parent, label, tint, opacity))
        parent.bind("<Configure>", self.schedule, add="+")
        parent.bind("<Map>", self.schedule, add="+")
        return label

    def schedule(self, event=None):
        if self.pending is None:
            self.pending = self.window.after(45, self.paint)

    def paint(self):
        self.pending = None
        width, height = self.window.winfo_width(), self.window.winfo_height()
        if min(width, height) < 10:
            return
        size = width, height
        if self.cached_size != size:
            self.cached_size = size
            self.generation += 1
            self.rendered = render_full_window_art(self.source, size, self.branded) if self.source is not None else None
        root_x, root_y = self.window.winfo_rootx(), self.window.winfo_rooty()
        for parent, label, tint, opacity in self.layers:
            if not parent.winfo_ismapped() or not label.winfo_exists():
                continue
            if self.rendered is None:
                label.configure(image="")
                label.wallpaper_photo = None
                continue
            x, y = parent.winfo_rootx() - root_x, parent.winfo_rooty() - root_y
            w, h = parent.winfo_width(), parent.winfo_height()
            # Scroll panes can be taller than the window. Only draw the visible
            # slice, without enlarging their native content region.
            right, bottom = min(x + w, width), min(y + h, height)
            left, top = max(x, 0), max(y, 0)
            if right <= left or bottom <= top or w < 2 or h < 2:
                continue
            key = self.generation, left, top, right, bottom, x, y
            if getattr(label, "wallpaper_rect", None) == key:
                continue
            crop = self.rendered.crop((left, top, right, bottom))
            crop = tint_surface(crop, tint, opacity, label.wallpaper_radius,
                                (x - left, y - top, x + w - left - 1, y + h - top - 1))
            photo = ImageTk.PhotoImage(crop, master=label)
            label.place_configure(x=left-x, y=top-y, width=right-left,
                                  height=bottom-top, relwidth=0, relheight=0)
            label.configure(image=photo, anchor="nw")
            label.wallpaper_rect = key
            label.wallpaper_photo = photo
