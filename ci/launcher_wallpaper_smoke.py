"""Render the real Tk launcher shell on the Windows QA desktop."""
import os
from pathlib import Path
import tempfile
import time
from unittest.mock import patch


def drain(app, until, timeout=6):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.update()
        if until():
            return
        time.sleep(0.03)
    raise AssertionError("Wallpaper UI did not settle")


def main():
    with tempfile.TemporaryDirectory(prefix="sparky-wallpaper-qa-") as tmp:
        with patch.dict(os.environ, {"APPDATA": tmp, "LOCALAPPDATA": tmp}):
            from main import SparkyLauncher
            from tab_main import MainAndAddonsTabs
            import customtkinter as ctk

            def fake_ranking(tabs):
                tabs._clear_list(tabs.ranking_box)
                for label in ("Тестовый сервер 1", "Тестовый сервер 2", "Тестовый сервер 3"):
                    card = ctk.CTkFrame(tabs.ranking_box, fg_color="#FFFFFF")
                    card.pack(fill="x", padx=12, pady=10)
                    ctk.CTkLabel(card, text=label, height=48, text_color="#203D59").pack(fill="x")

            with patch.object(MainAndAddonsTabs, "refresh_ranking", fake_ranking):
                app = SparkyLauncher()
            try:
                app.geometry("1180x760+20+20")
                app.lift()
                app.attributes("-topmost", True)
                assert app.wallpaper is not None, "Windows must use full-window wallpaper"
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
                app._nav_buttons["settings"].invoke()
                drain(app, lambda: app.tab_settings.winfo_ismapped() and populated(app.sidebar))
                app._nav_buttons["play"].invoke()
                drain(app, lambda: app.tab_play.winfo_ismapped() and populated(rank))
                old_width = app.winfo_width()
                app.geometry("1060x700+20+20")
                drain(app, lambda: app.winfo_width() != old_width and wallpaper.cached_size[0] == app.winfo_width())
                assert populated(app.sidebar) and populated(rank), "Resize lost wallpaper"
                # Capture a desktop-size view for visual review. Individual
                # widgets above are also verified directly, without OCR.
                app.geometry("1180x760+20+20")
                prior_width = app.winfo_width()
                drain(app, lambda: wallpaper.cached_size[0] == app.winfo_width() and app.winfo_width() != prior_width)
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
