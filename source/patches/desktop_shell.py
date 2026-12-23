"""Native launcher shell. Project services share the launcher workspace."""
from launcher_icons import icon
from pathlib import Path
import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk

from config import APP_VERSION, save_config
from connection_history import load_connection_history
from project_services import project_url

BG = ("#f3f8fc", "#101e2c")
PANEL = ("#ffffff", "#182c3d")
INK = ("#203d59", "#e7f4ff")
MUTED = ("#526c81", "#afc5d5")
LINE = ("#c7dce9", "#304b60")
SOFT = ("#e5f5ff", "#203e56")
ACTION = ("#176ba5", "#85d4ff")
HERO = ("#d8f1ff", "#1d435c")
BLUE = "#176ba5"
NAV = (
    ("home", "Главная", "home"), ("play", "Играть", "play"),
    ("accounts", "Библиотека", "library"), ("addons", "Моды и сборки", "filter"),
    ("friends", "Друзья", "friends"),
    ("match", "Знакомства", "heart"), ("servers", "Серверы", "monitoring"),
    ("market", "Магазин", "market"), ("achievements", "Достижения", "adventures"),
    ("ai", "Sparky AI", "ai"), ("settings", "Настройки", "settings"),
)


def font(size, bold=False):
    return ("Segoe UI", size, "bold" if bold else "normal")


def label(parent, text, size=14, bold=False, color=INK, **options):
    return ctk.CTkLabel(parent, text=text, font=font(size, bold), text_color=color,
                        anchor="w", height=size + 5, **options)


def button(parent, text, cmd, glyph=None, *, primary=False, outline=False, **options):
    props = dict(width=36, height=37, corner_radius=11, border_spacing=5,
                 fg_color=BLUE if primary else PANEL if outline else "transparent",
                 border_width=1 if outline else 0, border_color=LINE,
                 hover_color="#125989" if primary else SOFT,
                 text_color="white" if primary else INK, font=font(14, primary))
    props.update(options)
    if glyph:
        props["image"] = icon(glyph)
    return ctk.CTkButton(parent, text=text, command=cmd, **props)


def card(parent, **props):
    return ctk.CTkFrame(parent, fg_color=PANEL, border_width=1, border_color=LINE,
                        corner_radius=16, **props)


class DesktopShell:
    def __init__(self, app):
        self.app = app
        self.surface = self.host = self._match = None
        self.current = "home"
        app.configure(fg_color=BG)
        app.grid_columnconfigure(1, weight=1)
        app.grid_rowconfigure(1, weight=1)
        self._top()
        self._side()
        app.workspace = ctk.CTkFrame(app, corner_radius=0, fg_color=BG)
        app.workspace.grid(row=1, column=1, sticky="nsew")
        app.add_wallpaper_surface(app.workspace)
        app.workspace.grid_rowconfigure(1, weight=1)
        app.workspace.grid_columnconfigure(0, weight=1)
        app.page_title = label(app.workspace, "Главная", 30, True)
        app.page_title.grid(row=0, column=0, sticky="w", padx=40, pady=(23, 16))
        self.update_button = button(app.workspace, f"Проверить обновления · {APP_VERSION}",
                                    lambda: app._check_launcher_updates(manual=True), "download", outline=True)
        app.content = ctk.CTkFrame(app.workspace, fg_color="transparent")
        app.content.grid(row=1, column=0, sticky="nsew", padx=40, pady=(0, 10))
        self.home = ctk.CTkFrame(app.content, fg_color="transparent")
        self._home()
        self._bottom()
        self.compact = None
        self.history_key = None
        app.bind("<Configure>", self._resize, add="+")
        app.bind("<Control-f>", lambda event: self.search.focus_set(), add="+")

    def _top(self):
        app = self.app
        frame = ctk.CTkFrame(app, fg_color=PANEL, height=68, corner_radius=0)
        frame.grid(row=0, column=0, columnspan=2, sticky="ew")
        frame.grid_propagate(False)
        frame.grid_columnconfigure(1, weight=1)
        frame.grid_rowconfigure(0, weight=1)
        ctk.CTkFrame(frame, height=1, fg_color=LINE).grid(row=1, column=0, columnspan=3, sticky="ew")
        brand = label(frame, "  Sparky Launcher", 19, True, image=icon("brand", 38), compound="left", cursor="hand2")
        brand.grid(row=0, column=0, padx=(24, 16))
        brand.bind("<Button-1>", lambda e: app.show_tab("home"))
        search = ctk.CTkFrame(frame, fg_color=BG, height=37, width=400, corner_radius=12)
        search.grid(row=0, column=1, sticky="w", padx=(0, 10))
        search.pack_propagate(False)
        label(search, "", image=icon("search")).pack(side="left", padx=(12, 4))
        self.search = ctk.CTkEntry(search, placeholder_text="Поиск по лаунчеру", font=font(14),
                                   fg_color=BG, border_width=0, text_color=INK, placeholder_text_color=MUTED)
        self.search.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.search.bind("<Return>", self._find)
        self.search.bind("<Escape>", lambda e: self.search.delete(0, "end"))
        tools = ctk.CTkFrame(frame, fg_color="transparent")
        tools.grid(row=0, column=2, sticky="e", padx=(0, 20))
        for title, glyph, action in (
                ("Спарки", "brand", lambda: self.social.wallet()),
                ("Launcher Plus", None, lambda: messagebox.showinfo("Launcher Plus", "Подписка пока недоступна.", parent=app)),
                ("", "download", self.downloads), ("", "bell", lambda: self.web("notifications")),
                ("", "moon", self.switch_theme)):
            control = button(tools, title, action, glyph)
            control.pack(side="left", padx=4)
            if glyph == "bell":
                self.bell = control
        ctk.CTkFrame(tools, width=1, height=36, fg_color=LINE).pack(side="left", padx=7)
        self.account_button = button(tools, "Войти", lambda: self.social.account_action(), "profile")
        self.account_button.pack(side="left", padx=3)

    def _side(self):
        app = self.app
        side = app.sidebar = ctk.CTkFrame(app, width=212, fg_color=PANEL, corner_radius=0)
        side.grid(row=1, column=0, sticky="ns")
        side.pack_propagate(False)
        app.add_wallpaper_surface(side, "#EAF7FF", 0.64)
        ctk.CTkFrame(side, width=1, fg_color=LINE).pack(side="right", fill="y")
        for i, (key, title, glyph) in enumerate(NAV):
            if i in (5, 11):
                ctk.CTkFrame(side, height=1, fg_color=LINE).pack(fill="x", padx=24, pady=8)
            nav = button(side, title, lambda name=key: self.navigate(name), glyph,
                         anchor="w", border_spacing=6, corner_radius=10)
            nav.pack(fill="x", padx=12, pady=(18 if not i else 3, 0))
            app._nav_buttons[key] = nav

    def _home(self):
        page, app = self.home, self.app
        page.grid_columnconfigure((0, 1), weight=1, uniform="cards")
        self.hero = ctk.CTkFrame(page, fg_color=HERO, border_color=LINE, border_width=1,
                                height=205, corner_radius=24)
        self.hero.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 17))
        self.hero.pack_propagate(False)
        self.mascot = label(self.hero, "", image=icon("axolotl", 155))
        self.mascot.pack(side="right", padx=(8, 84))
        group = ctk.CTkFrame(self.hero, fg_color="transparent")
        group.pack(side="left", padx=(28, 0))
        self.hero_title = label(group, "Выберите сборку", 36, True)
        self.hero_title.pack(anchor="w")
        self.hero_hint = label(group, "Откройте игровой профиль из библиотеки.", 16, color=MUTED)
        self.hero_hint.pack(anchor="w", pady=(6, 10))
        button(group, "Открыть библиотеку", lambda: app.show_tab("accounts"), primary=True,
               width=202, height=43, font=font(16, True)).pack(anchor="w")
        self.cards = []
        for i, (title, hint, glyph, action) in enumerate((
                ("Друзья", "Войдите в Sparky ID, чтобы увидеть друзей.", "friends", lambda: app.show_tab("friends")),
                ("Достижения", "Откройте свой прогресс через Sparky ID.", "adventures", lambda: self.web("achievements")),
                ("Загрузки", "Активных загрузок нет.", "download", self.downloads),
                ("Игровая статистика", "Здесь появится история ваших запусков.", "chart",
                 lambda: app.main_tabs.show_connection_history()))):
            box = card(page, height=82, cursor="hand2")
            box.grid(row=1+i//2, column=i%2, sticky="ew", padx=(7, 0) if i%2 else (0, 7), pady=(0, 14))
            box.grid_propagate(False)
            box.grid_columnconfigure(1, weight=1)
            box.grid_rowconfigure((0, 1), weight=1)
            label(box, "", image=icon(glyph, 36)).grid(row=0, column=0, rowspan=2, padx=(18, 12))
            label(box, title, 17, True).grid(row=0, column=1, sticky="sw")
            description = label(box, hint, color=MUTED, justify="left")
            description.grid(row=1, column=1, sticky="nw", pady=(2, 0))
            self.cards.append(description)
            label(box, "", image=icon("forward", 17)).grid(row=0, column=2, rowspan=2, padx=(3, 18))
            for widget in [box, *box.winfo_children()]:
                widget.bind("<Button-1>", lambda e, fn=action: fn())
        quick = card(page)
        quick.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(3, 0))
        label(quick, "Быстрые действия", 17, True).pack(anchor="w", padx=18, pady=(16, 12))
        actions = ctk.CTkFrame(quick, fg_color="transparent")
        actions.pack(fill="x", padx=18, pady=(0, 16))
        for text, glyph, action, w in (
                ("Найти сервер", "monitoring", lambda: app.show_tab("servers"), 145),
                ("Импорт сборки", "upload", lambda: app.profile_tabs.import_game_profile(), 156),
                ("Резервные копии", "save", lambda: app.profile_tabs.show_world_backups_dialog(), 170)):
            button(actions, text, action, glyph, outline=True, width=w, height=39).pack(side="left", padx=(0, 8))

    def _bottom(self):
        app = self.app
        self.footer = frame = ctk.CTkFrame(app, fg_color=PANEL, corner_radius=0, height=73)
        frame.grid(row=2, column=0, columnspan=2, sticky="ew")
        frame.pack_propagate(False)
        ctk.CTkFrame(frame, fg_color=LINE, height=1).pack(fill="x")
        label(frame, "", image=icon("play", 44)).pack(side="left", padx=(26, 14))
        desc = ctk.CTkFrame(frame, fg_color="transparent")
        desc.pack(side="left")
        self.selected = label(desc, "Профиль не выбран", 16, True)
        self.selected.pack(anchor="w")
        self.detail = label(desc, "Выберите сборку для запуска", 13, color=MUTED)
        self.detail.pack(anchor="w")
        self.meta = []
        for name in ("Minecraft и загрузчик —", "Память —"):
            ctk.CTkFrame(frame, width=1, height=19, fg_color=LINE).pack(side="left", padx=15)
            item = label(frame, name, 13, color=MUTED)
            item.pack(side="left")
            self.meta.append(item)
        self.play = button(frame, "Играть", self.launch, primary=True, width=92, height=43,
                           state="disabled", fg_color=SOFT, text_color_disabled=MUTED)
        self.play.pack(side="right", padx=(14, 26))
        button(frame, "Выбрать профиль", self.pick, outline=True, width=165, height=42).pack(side="right")

    def _resize(self, event):
        if event.widget is not self.app:
            return
        w, h = self.app._reverse_window_scaling(event.width), self.app._reverse_window_scaling(event.height)
        compact = w < 1190 or h < 775
        if self.compact == compact:
            return
        self.compact = compact
        if self.current == "home":
            self.update_button.grid(row=0, column=0, sticky="e", padx=22 if compact else 40)
        self.app.content.grid_configure(padx=22 if compact else 40)
        self.app.page_title.grid_configure(padx=22 if compact else 40, pady=(12, 9) if compact else (23, 16))
        self.hero.configure(height=148 if compact else 205)
        self.hero.grid_configure(pady=(0, 10 if compact else 17))
        self.hero_title.configure(font=font(28 if compact else 36, True))
        self.mascot.configure(image=icon("axolotl", 118 if compact else 155))
        self.mascot.pack_configure(padx=(8, 42 if compact else 84))
        for item in self.cards:
            item.configure(wraplength=250 if compact else 0, font=font(13 if compact else 14))
            item.master.grid_configure(pady=(0, 9 if compact else 14))
        for nav in self.app._nav_buttons.values():
            nav.configure(height=35 if compact else 37)

    def attach(self, social):
        self.social = social
        app = self.app
        app._page_frames["home"] = self.home

    def switch_theme(self):
        mode = "dark" if ctk.get_appearance_mode() == "Light" else "light"
        ctk.set_appearance_mode(mode)
        if self.surface:
            self.surface.theme(mode == "dark")
            self.surface.view.reload()
        if self.app.wallpaper:
            self.app.wallpaper.schedule()
        self.app.config_data["desktop_theme"] = mode
        save_config(self.app.config_data)

    def _find(self, event):
        text = self.search.get().strip().casefold()
        if not text:
            return
        for key, name, _ in NAV:
            if text in name.casefold():
                self.navigate(key)
                return
        self.app.show_tab("friends")
        self.social.find(text)

    def web(self, name):
        return self.open_page(project_url(name), name)

    def close_pages(self):
        if self._match:
            self._match.stop.set()
            self._match = None
        if self.surface:
            self.surface.close()
            self.surface = None
        if self.host:
            self.host.destroy()
            self.host = None

    def open_page(self, url, name, local=""):
        from launcher_surface import Surface, allowed
        if not allowed(url, local):
            return False
        app = self.app
        if not local and self._match:
            self._match.stop.set()
            self._match = None
        for frame in app._page_frames.values():
            frame.pack_forget()
        app.main_tabs.full_launch_bar.grid_remove()
        self.footer.grid()
        self.current = name
        titles = dict(home="Sparky Project", profile="Профиль", login="Sparky ID",
                      messages="Сообщения", notifications="Уведомления", support="Помощь",
                      server="Сервер", friends="Друзья")
        titles.update({k: title for k, title, _ in NAV if k != "home"})
        self.update_button.grid_remove()
        app.page_title.configure(text=titles.get(name, "Sparky Project"))
        for key, nav in app._nav_buttons.items():
            nav.configure(fg_color=SOFT if key == name else "transparent",
                          text_color=ACTION if key == name else INK)
        if self.host is None:
            self.host = tk.Frame(app.content, bd=0, highlightthickness=0)
            self.host.bind("<Configure>", lambda e: self.surface and self.surface.resize())
        self.host.pack(fill="both", expand=True)
        self.host.update_idletasks()
        try:
            if not self.surface:
                self.surface = Surface(self.host)
            if (not local and name != "login" and self.social and self.social.account
                    and self.social.client and getattr(self.surface, "bind_session", None)
                    and not getattr(self.surface, "_bound", False)):
                from sparky_session import current
                cookie = current(self.social.client.http)
                if cookie:
                    self.surface.bind_session(cookie)
                    self.surface._bound = True
            self.surface.load(url, local, ctk.get_appearance_mode() == "Dark")
        except (ImportError, OSError, RuntimeError, ValueError):
            self.close_pages()
            self.show("home")
            messagebox.showwarning("Sparky Project", "Не удалось запустить встроенный раздел. Проверьте установку Лаунчера.")
            return False
        return True

    def navigate(self, name):
        if name == "match":
            if not self.social.account:
                self.social.account_action(after_login=lambda: self.navigate("match"))
                return
            from match_window import MatchWindow
            previous = getattr(self, "_match", None)
            if previous:
                previous.stop.set()
            self._match = MatchWindow(self.social, ctk.get_appearance_mode().lower())
            if not self._match.open(lambda url: self.open_page(url, "match", self._match.host)):
                self._match = None
            return
        if name in self.app._page_frames:
            self.app.show_tab(name)
        else:
            self.web(name)

    def show(self, name):
        app = self.app
        if name not in app._page_frames:
            return
        if self.surface:
            self.surface.view.hide()
            self.host.pack_forget()
        self.current = name
        for frame in app._page_frames.values():
            frame.pack_forget()
        app._page_frames[name].pack(fill="both", expand=True)
        for key, nav in app._nav_buttons.items():
            nav.configure(fg_color=SOFT if key == name else "transparent",
                          text_color=ACTION if key == name else INK)
        if name == "home":
            self.update_button.grid(row=0, column=0, sticky="e", padx=22 if self.compact else 40)
        else:
            self.update_button.grid_remove()
        app.page_title.configure(text=next(title for key, title, _ in NAV if key == name))
        if name == "play":
            self.footer.grid_remove()
            app.main_tabs.full_launch_bar.grid()
        else:
            app.main_tabs.full_launch_bar.grid_remove()
            self.footer.grid()
        app.main_tabs.sync_launch_bar()
        if name == "addons" and not app.main_tabs._shaders_started:
            app.main_tabs.refresh_shaders()
        if name == "friends" and self.social:
            self.social.refresh()

    def pick(self):
        self.app.main_tabs.open_version_picker()

    def launch(self):
        self.app.show_tab("play")
        self.app.main_tabs.start_launch()

    def downloads(self):
        self.app.show_tab("addons" if self.app.main_tabs._addon_busy else "play")

    def sync_profile(self, version):
        cfg, tabs = self.app.config_data, self.app.main_tabs
        selected = version and (version.key or cfg.get("desktop_default_selected"))
        title = version.title if selected else ""
        self.selected.configure(text=(title[:22] + "…" if len(title) > 23 else title) or "Профиль не выбран")
        self.detail.configure(text=cfg["active_nick"] if title else "Выберите сборку для запуска")
        self.hero_title.configure(text=(title[:22] + "…" if len(title) > 23 else title) or "Выберите сборку")
        self.hero_hint.configure(text="Параметры запуска доступны в разделе «Играть»." if title else "Откройте игровой профиль из библиотеки.")
        self.meta[0].configure(text=version.subtitle[:26] if title else "Minecraft и загрузчик —")
        self.meta[1].configure(text=f"Память {cfg['ram_gb']} ГБ" if title else "Память —")
        ready = bool(title and not tabs._launching and not tabs._addon_busy)
        self.play.configure(state="normal" if ready else "disabled", fg_color=BLUE if ready else SOFT)
        self.cards[2].configure(text="Установка дополнений…" if tabs._addon_busy else
                                "Выполняется запуск игры." if tabs._launching else "Активных загрузок нет.")
        if self.current == "home":
            path = Path(tabs.active_game_dir()) / "connection_history.json"
            try:
                stamp = path.stat().st_mtime_ns
            except OSError:
                stamp = None
            if self.history_key != (path, stamp):
                self.history_key = (path, stamp)
                entries = load_connection_history(path)
                count = sum(1 for item in entries if item.get("connected_at") and item.get("address"))
                self.cards[3].configure(text=f"Подтверждённых подключений · {count}" if count else
                                        "Здесь появится история ваших запусков.")
