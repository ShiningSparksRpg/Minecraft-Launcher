"""SparkyLauncher desktop application entry point."""
from __future__ import annotations

import os
import queue
import tkinter as tk
from tkinter import filedialog

import customtkinter as ctk
from PIL import Image

from config import load_config, save_config, resource_path, APP_VERSION
from tab_main import MainAndAddonsTabs
from tab_profile_settings import ProfileAndSettingsTabs

COLORS = {
    "window": "#EAF7FF",
    "sidebar": "#D9F0FF",
    "panel": "#FFFFFF",
    "panel_alt": "#C8E8FA",
    "blue": "#69BFEA",
    "blue_hover": "#329FD8",
    "text": "#17364D",
    "muted": "#58788F",
    "gold": "#24577D",
}


class SparkyLauncher(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.config_data = load_config()
        self._ui_queue: queue.Queue = queue.Queue()
        self._closing = False
        self._page_frames: dict[str, ctk.CTkFrame] = {}
        self._nav_buttons: dict[str, ctk.CTkButton] = {}

        ctk.set_appearance_mode("light")
        ctk.set_default_color_theme("blue")
        self.configure(fg_color=COLORS["window"])
        self.title(f"Sparky Launcher · Minecraft Java · {APP_VERSION} · Ice Side News")
        self.geometry(self.config_data.get("window_size", "1180x760"))
        self.minsize(1000, 680)
        self.resizable(True, True)

        icon_file = resource_path("icon.ico")
        if os.path.isfile(icon_file):
            try:
                self.iconbitmap(icon_file)
            except Exception:
                pass

        self._build_shell()
        self._build_pages()
        self.show_tab("play")
        self.after(40, self._drain_ui_queue)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_shell(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.sidebar = ctk.CTkFrame(self, width=184, corner_radius=0, fg_color=COLORS["sidebar"])
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)

        brand = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        brand.pack(fill="x", padx=18, pady=(24, 28))
        ctk.CTkLabel(brand, text="✦ SPARKY", text_color=COLORS["text"],
                     font=ctk.CTkFont(family="Arial", size=25, weight="bold")).pack(anchor="w")
        ctk.CTkLabel(brand, text="LAUNCHER", text_color=COLORS["blue"],
                     font=ctk.CTkFont(family="Arial", size=12, weight="bold")).pack(anchor="w", padx=3, pady=(0, 3))
        ctk.CTkLabel(brand, text="ТВОЙ MINECRAFT. ТВОИ ПРАВИЛА.", text_color=COLORS["muted"],
                     font=ctk.CTkFont(size=9)).pack(anchor="w", padx=3)

        ctk.CTkLabel(self.sidebar, text="МЕНЮ", text_color="#7895A8",
                     font=ctk.CTkFont(size=10, weight="bold")).pack(anchor="w", padx=20, pady=(0, 8))
        nav_items = [
            ("play", "▶", "Главная"),
            ("addons", "◇", "Моды и дополнения"),
            ("servers", "◎", "Серверы"),
            ("accounts", "◉", "Аккаунты"),
            ("settings", "⚙", "Настройки"),
        ]
        for key, glyph, label in nav_items:
            btn = ctk.CTkButton(
                self.sidebar, text=f"{glyph}    {label}", anchor="w", height=43,
                corner_radius=10, fg_color="transparent", hover_color=COLORS["panel_alt"],
                text_color=COLORS["muted"], font=ctk.CTkFont(size=13, weight="bold"),
                command=lambda page=key: self.show_tab(page),
            )
            btn.pack(fill="x", padx=12, pady=3)
            self._nav_buttons[key] = btn

        self.sidebar_footer = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        self.sidebar_footer.pack(side="bottom", fill="x", padx=18, pady=18)
        ctk.CTkLabel(self.sidebar_footer, text="SPARKY MONITORING", text_color=COLORS["blue"],
                     font=ctk.CTkFont(size=10, weight="bold")).pack(anchor="w")
        ctk.CTkLabel(self.sidebar_footer, text=f"Версия {APP_VERSION}", text_color="#7895A8",
                     font=ctk.CTkFont(size=10)).pack(anchor="w", pady=(3, 0))

        self.workspace = ctk.CTkFrame(self, fg_color=COLORS["window"], corner_radius=0)
        self.workspace.grid(row=0, column=1, sticky="nsew", padx=0, pady=0)
        self.workspace.grid_rowconfigure(1, weight=1)
        self.workspace.grid_columnconfigure(0, weight=1)

        self.header = ctk.CTkFrame(self.workspace, fg_color="transparent", height=76)
        self.header.grid(row=0, column=0, sticky="ew", padx=20, pady=(8, 4))
        self.header.grid_columnconfigure(0, weight=1)
        self.page_title = ctk.CTkLabel(self.header, text="Добро пожаловать", text_color=COLORS["text"],
                                       font=ctk.CTkFont(size=24, weight="bold"))
        self.page_title.grid(row=0, column=0, sticky="sw")
        self.page_subtitle = ctk.CTkLabel(self.header, text="Твоя игровая библиотека в одном месте",
                                          text_color=COLORS["muted"], font=ctk.CTkFont(size=12))
        self.page_subtitle.grid(row=1, column=0, sticky="nw", pady=(2, 0))
        badge_frame = ctk.CTkFrame(self.header, fg_color=COLORS["panel"], corner_radius=16)
        badge_frame.grid(row=0, column=1, rowspan=2, sticky="e", padx=(12, 0))
        self.account_badge = ctk.CTkLabel(badge_frame, text="● Локальный профиль", text_color=COLORS["gold"],
                                          font=ctk.CTkFont(size=11, weight="bold"))
        self.account_badge.pack(padx=13, pady=8)

        self.content = ctk.CTkFrame(self.workspace, fg_color="transparent")
        self.content.grid(row=1, column=0, sticky="nsew", padx=14, pady=(4, 8))

    def _build_pages(self):
        # Existing feature modules are retained; only their host layout and visual shell change.
        self.tab_play = ctk.CTkFrame(self.content, fg_color=COLORS["panel"], corner_radius=18)
        self.tab_addons = self._new_page()
        self.tab_servers = self._new_page()
        self.tab_accounts = self._new_page()
        self.tab_settings = self._new_page()

        main_tabs = MainAndAddonsTabs(self)
        self.main_tabs = main_tabs
        main_tabs.build_play_tab(self.tab_play)
        main_tabs.build_launch_bar(self.workspace)
        main_tabs.build_addons_tab(self.tab_addons)
        main_tabs.build_servers_tab(self.tab_servers)
        profile_tabs = ProfileAndSettingsTabs(self, main_tabs.current_nick_label)
        profile_tabs.build_accounts_tab(self.tab_accounts)
        profile_tabs.build_settings_tab(self.tab_settings)

        self._page_frames = {
            "play": self.tab_play,
            "addons": self.tab_addons,
            "servers": self.tab_servers,
            "accounts": self.tab_accounts,
            "settings": self.tab_settings,
        }

    def _new_page(self):
        return ctk.CTkFrame(self.content, fg_color=COLORS["panel"], corner_radius=18)

    def dispatch_ui(self, callback):
        """Queue UI updates from workers; Tk widgets are touched on the UI thread only."""
        if not self._closing:
            self._ui_queue.put(callback)

    def _drain_ui_queue(self):
        if self._closing:
            return
        for _ in range(100):
            try:
                callback = self._ui_queue.get_nowait()
            except queue.Empty:
                break
            try:
                callback()
            except Exception as exc:
                print(f"UI callback error: {exc}")
        self.after(40, self._drain_ui_queue)

    def _on_close(self):
        self._closing = True
        self.destroy()

    def show_tab(self, name):
        titles = {
            "play": ("Добро пожаловать в SPARKY", "Выбери сборку и отправляйся в игру"),
            "addons": ("Моды и дополнения", "Персонализируй Minecraft под себя"),
            "servers": ("Каталог серверов", "Находи миры и подключайся к друзьям"),
            "accounts": ("Игровые аккаунты", "Управляй локальными профилями игрока"),
            "settings": ("Настройки лаунчера", "Производительность, Java и диагностика"),
        }
        if name not in self._page_frames:
            return
        for frame in self._page_frames.values():
            frame.pack_forget()
        self._page_frames[name].pack(fill="both", expand=True)
        for key, button in self._nav_buttons.items():
            active = key == name
            button.configure(
                fg_color=COLORS["panel_alt"] if active else "transparent",
                text_color=COLORS["text"] if active else COLORS["muted"],
                hover_color=COLORS["panel_alt"],
            )
        title, subtitle = titles[name]
        self.page_title.configure(text=title)
        self.page_subtitle.configure(text=subtitle)
        self.main_tabs.sync_launch_bar()

    def choose_background(self):
        path = filedialog.askopenfilename(filetypes=[("Images", "*.png *.jpg *.jpeg")])
        if path:
            self.config_data["bg_path"] = path
            save_config(self.config_data)
            self.apply_background(path)

    def apply_background(self, custom_path):
        if hasattr(self, "main_tabs") and hasattr(self.main_tabs, "refresh_background"):
            self.main_tabs.refresh_background()


if __name__ == "__main__":
    app = SparkyLauncher()
    app.mainloop()
