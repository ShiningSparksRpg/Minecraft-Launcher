"""Render the real Tk launcher shell on the Windows QA desktop."""
import os
from pathlib import Path
import tempfile
import time
from unittest.mock import patch


def drain(app, until, timeout=6, stage="startup"):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.update()
        if until():
            return
        time.sleep(0.03)
    raise AssertionError(f"Wallpaper UI did not settle ({stage}; actual={app.winfo_width()}x{app.winfo_height()}, screen={app.winfo_screenwidth()}x{app.winfo_screenheight()})")


def main():
    with tempfile.TemporaryDirectory(prefix="sparky-wallpaper-qa-") as tmp:
        with patch.dict(os.environ, {"APPDATA": tmp, "LOCALAPPDATA": tmp}):
            from main import SparkyLauncher
            from tab_main import MainAndAddonsTabs
            from PIL import Image, ImageDraw

            def fake_ranking(tabs):
                tabs._clear_list(tabs.ranking_box)
                tabs.ranking_status.configure(text="Sparky Monitoring · 3 сервера")
                for index, name in enumerate(("Ледяная гавань", "Искристый мир", "Снежные острова"), 1):
                    banner = Image.new("RGB", (602, 146), ("#337FAE", "#2763A5", "#3B8EAE")[index - 1])
                    logo = Image.new("RGB", (96, 96), "#E5F5FF")
                    ImageDraw.Draw(banner).polygon([(210, 146), (370, 18), (526, 146)], fill="#72C9F5")
                    ImageDraw.Draw(logo).rounded_rectangle((16, 16, 80, 80), radius=20, fill="#176BA5")
                    tabs._add_ranking_card({
                        "rank": index, "id": index, "name": name, "rating_points": 12 - index,
                        "online": index != 3, "players_online": 10, "players_max": 50,
                        "address": "qa.example.invalid", "version": "1.21.11"
                    }, logo, banner)

            with patch.object(MainAndAddonsTabs, "refresh_ranking", fake_ranking):
                app = SparkyLauncher()
            try:
                app.geometry("1180x760+20+20")
                app.lift()
                app.attributes("-topmost", True)
                assert app.wallpaper is not None, "Windows must use full-window wallpaper"
                assert app.brand_mark is not None, "Approved Sparky logo asset missing"
                wallpaper = app.wallpaper
                def visible(parent):
                    return next(label for frame,label,_,_ in wallpaper.layers if frame is parent)
                def populated(widget):
                    return bool(getattr(visible(widget), "wallpaper_photo", None))
                rank = app.main_tabs.ranking_box
                drain(app, lambda: all(populated(w) for w in (app, app.sidebar, app.workspace, app.tab_play, rank)))
                rank_layer = visible(rank)
                app.main_tabs._clear_list(rank)
                assert rank_layer.winfo_exists(), "Ranking refresh removed its wallpaper"
                fake_ranking(app.main_tabs)
                assert not hasattr(app.main_tabs, "_hero_image"), "A separate art panel was rendered"
                assert "🩵" not in app.page_title.cget("text"), "Unsupported glyph returned"
                assert any(getattr(layer, "wallpaper_radius", 0) > 0 for _, layer, _, _ in wallpaper.layers)
                app._allow_motion = True
                app._nav_buttons["settings"].invoke()
                assert app._tab_motion_job is not None, "No navigation transition"
                app._nav_buttons["servers"].invoke()
                drain(app, lambda: app._tab_motion_job is None and app.tab_servers.winfo_ismapped(), stage="rapid tab switch")
                assert not app.tab_settings.winfo_ismapped(), "A cancelled transition reopened its page"
                app._allow_motion = False
                app._nav_buttons["play"].invoke()
                assert app._tab_motion_job is None, "Reduced motion queued an animation"
                drain(app, lambda: app.tab_play.winfo_ismapped() and populated(rank))
                def actual_size():
                    return app.winfo_width(), app.winfo_height()

                def resize(geometry):
                    app.geometry(geometry)
                    app.update_idletasks()
                    drain(app, lambda: wallpaper.cached_size == actual_size(), stage=geometry)
                    return actual_size()

                # Windows hosted desktops may clamp both requested widths to
                # the same screen width. Exercise an actual two-axis layout
                # transition, so a change of height also tests repainting.
                original_size = actual_size()
                generation = wallpaper.generation
                for geometry in ("1000x680+0+0", "1180x740+0+0", "1050x720+0+0"):
                    if resize(geometry) != original_size:
                        break
                else:
                    raise AssertionError(f"Host did not resize the launcher from {original_size}")
                assert wallpaper.generation > generation, "Resize did not regenerate artwork"
                for parent in (app.sidebar, rank):
                    assert populated(parent), "Resize lost wallpaper"
                    assert visible(parent).wallpaper_rect[0] == wallpaper.generation, "Resize left a stale crop"

                # Capture a real desktop view and retain the navigation and
                # actual repaint checks above, whether or not width is clamped.
                resize("1180x740+0+0")
                from PIL import ImageGrab
                x, y = app.winfo_rootx(), app.winfo_rooty()
                image = ImageGrab.grab(bbox=(x, y, x + app.winfo_width(), y + app.winfo_height()))
                assert len(image.getcolors(maxcolors=512) or range(513)) > 100, "Blank QA screenshot"
                image.save(Path.cwd() / "SparkyLauncher-full-window-QA.png")
                print("Full wallpaper visible behind sidebar and ranking; navigation and resize passed")
            finally:
                app.destroy()


if __name__ == "__main__":
    main()
