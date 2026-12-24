"""Native launcher shell. Project services share the launcher workspace."""
from launcher_icons import icon
import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk

from config import APP_VERSION, save_config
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
    ("home", "Главная", "home"), ("accounts", "Библиотека", "library"),
    ("servers", "Серверы", "monitoring"), ("friends", "Общение", "friends"),
    ("live", "Стримы", "play"), ("cosmetics", "Косметика", "market"),
    ("achievements", "Достижения", "adventures"), ("settings", "Настройки", "settings"),
)
SUBPAGES = {"messages": "Сообщения", "addons": "Моды и сборки", "play": "Загрузки и история"}


def font(size, bold=False):
    return ("Segoe UI", size, "bold" if bold else "normal")


def update_widget(widget, **options):
    """CTk redraws canvases even on identical configure calls during polling."""
    changed = {key: value for key, value in options.items() if widget.cget(key) != value}
    if changed:
        widget.configure(**changed)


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
                ("", "download", self.downloads), ("", "bell", lambda: self.navigate("notifications")),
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
        page = self.home
        page.grid_columnconfigure(0, weight=1)
        self.hero = ctk.CTkFrame(page, fg_color=HERO, corner_radius=24)
        self.hero.grid(row=0, column=0, sticky="ew", pady=(0, 20))
        self.mascot = label(self.hero, "", image=icon("axolotl", 168))
        self.mascot.pack(side="right", padx=(8, 42), pady=24)
        left = ctk.CTkFrame(self.hero, fg_color="transparent")
        left.pack(side="left", padx=(30, 0), pady=26, fill="x", expand=True)
        label(left, "Запуск Minecraft", 30, True).pack(anchor="w")
        picks = ctk.CTkFrame(left, fg_color="transparent")
        picks.pack(fill="x", pady=(16, 20))

        def picker(title, width, command):
            box = ctk.CTkFrame(picks, fg_color="transparent")
            box.pack(side="left", padx=(0, 14))
            label(box, title, 14, color=MUTED).pack(anchor="w", pady=(0, 6))
            control = ctk.CTkButton(box, text="", image=icon("down", 16), compound="right",
                                    fg_color=PANEL, text_color=INK, hover_color=SOFT,
                                    font=font(16, True), corner_radius=10, width=width,
                                    height=44, command=command)
            control.pack()
            return control

        self.build_choice = picker("Версия и сборка", 200, self.pick)
        self.server_choice = picker("Сервер", 236, lambda: self.app.main_tabs.open_server_picker())
        actions = ctk.CTkFrame(left, fg_color="transparent")
        actions.pack(fill="x")
        self.start = button(actions, "Играть", self.launch, primary=True, width=200,
                            height=48, font=font(19, True))
        self.start.pack(side="left")
        self.launch_status = label(actions, "", 13, color=MUTED, wraplength=234, justify="left")
        self.launch_status.pack(side="left", padx=12)
        panel = card(page)
        panel.grid(row=1, column=0, sticky="new")
        head = ctk.CTkFrame(panel, fg_color="transparent")
        head.pack(fill="x", padx=20, pady=(16, 10))
        label(head, "Друзья в сети", 18, True).pack(side="left")
        self.online_count = label(head, "", 17, True, ACTION)
        self.online_count.pack(side="left")
        button(head, "Все друзья  →", self.all_friends, text_color=ACTION, font=font(14, True),
               height=24).pack(side="right")
        self.people = ctk.CTkFrame(panel, fg_color="transparent")
        self.people.pack(fill="x", padx=2, pady=(0, 3))

    def all_friends(self):
        if self.social:
            self.social.select("friends")
        self.app.show_tab("friends")

    def online(self, friends=(), message="Сейчас никого нет в сети."):
        from desktop_friends import PRESENCE
        visible = [p for p in friends if p.relationship == "accepted" and p.presence in PRESENCE]
        layout = tuple(p.account for p in visible[:3]), message if not visible else None
        update_widget(self.online_count, text=f"  {len(visible)}" if visible else "")
        if getattr(self, "_people_layout", None) == layout:
            for status, person in zip(self._people_status, visible):
                update_widget(status, text=PRESENCE[person.presence])
            return
        self._people_layout = layout
        self._people_status = []
        for widget in self.people.winfo_children():
            widget.destroy()
        if not visible:
            label(self.people, message, color=MUTED).pack(anchor="w", padx=20, pady=(8, 18))
        for person in visible[:3]:
            ctk.CTkFrame(self.people, height=1, fg_color=LINE).pack(fill="x", padx=20, pady=3)
            row = ctk.CTkFrame(self.people, fg_color="transparent")
            row.pack(fill="x", padx=20, pady=12)
            label(row, "●", 14, color=("#19875a", "#6adca8")).pack(side="left", padx=(0, 12))
            name = person.account.username
            label(row, name if len(name) <= 16 else name[:15] + "…", 16, True, width=155).pack(side="left")
            status = label(row, PRESENCE[person.presence], 14, color=MUTED)
            status.pack(side="left")
            self._people_status.append(status)
            button(row, "Написать", lambda uid=person.account.id: self._write_online(uid),
                   outline=True, width=110, height=32).pack(side="right")

    def _write_online(self, uid):
        for person in (self.social.snapshot or ((),))[0]:
            if person.account.id == uid and person.relationship == "accepted":
                self.social.message(person)
                break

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
        self.mascot.configure(image=icon("axolotl", 112 if compact else 168))
        self.mascot.pack_configure(padx=(6, 14) if compact else (8, 42))
        self.hero.grid_configure(pady=(0, 10 if compact else 20))
        for nav in self.app._nav_buttons.values():
            nav.configure(height=35 if compact else 37)

    def attach(self, social):
        from desktop_account import AccountPages
        self.social = social
        self.account_pages = AccountPages(self)
        from desktop_messages import DirectMessages
        self.chat = DirectMessages(self)
        self.library_actions()
        app = self.app
        app._page_frames["home"] = self.home

    def library_actions(self):
        parent = self.app.tab_accounts
        first = parent.winfo_children()[0]
        line = ctk.CTkFrame(parent, fg_color="transparent")
        line.pack(before=first, pady=(14, 0))
        self.versions = button(line, "Выбрать версию", self.pick, "library", outline=True, width=172)
        self.versions.pack(side="left", padx=6)
        self.mods = button(line, "Моды и сборки", lambda: self.app.show_tab("addons"),
                           "filter", outline=True, width=172)
        self.mods.pack(side="left", padx=6)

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
        if text in ("друзья", "сообщения", "друг"):
            self.all_friends()
            return
        if text in ("играть", "запуск"):
            self.app.show_tab("home")
            return
        if text in ("моды", "сборки", "шейдеры", "моды и сборки"):
            self.app.show_tab("addons")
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
        if self.chat.active:
            self.chat.close()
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
        from desktop_account import TITLES
        if name in TITLES and not local and url == project_url(name):
            self.account_pages.open(name)
            return True
        if name == "messages" and url == project_url("messages"):
            self.all_friends()
            return True
        from launcher_surface import Surface, allowed
        if not allowed(url, local):
            return False
        app = self.app
        if self.chat.active:
            self.chat.close()
        if not local and self._match:
            self._match.stop.set()
            self._match = None
        for frame in app._page_frames.values():
            frame.pack_forget()
        app.main_tabs.full_launch_bar.grid_remove()
        self.footer.grid()
        if self.current == "friends" and name != "friends" and self.social:
            self.social.rooms.detach()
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
        if name == "live":
            messagebox.showinfo("Стримы", "Трансляции пока недоступны.", parent=self.app)
            return
        if name == "cosmetics":
            self.app.show_tab("accounts")
            self.app.tab_accounts._parent_canvas.yview_moveto(0)
            return
        from desktop_account import TITLES
        if name in TITLES:
            self.account_pages.open(name)
            return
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
        if self.current == "friends" and name != "friends" and self.social:
            self.social.rooms.detach()
        if name != "messages" and self.chat.active:
            self.chat.close()
        if self.surface:
            self.surface.view.hide()
            self.host.pack_forget()
        self.current = name
        for frame in app._page_frames.values():
            frame.pack_forget()
        app._page_frames[name].pack(fill="both", expand=True)
        selected = {"messages": "friends", "addons": "accounts"}.get(name, name)
        for key, nav in app._nav_buttons.items():
            nav.configure(fg_color=SOFT if key == selected else "transparent",
                          text_color=ACTION if key == selected else INK)
        if name == "home":
            self.update_button.grid(row=0, column=0, sticky="e", padx=22 if self.compact else 40)
        else:
            self.update_button.grid_remove()
        from desktop_account import TITLES
        app.page_title.configure(text=TITLES.get(name) or SUBPAGES.get(name) or next(title for key, title, _ in NAV if key == name))
        if name == "home":
            self.footer.grid_remove()
            app.main_tabs.full_launch_bar.grid_remove()
        elif name == "play":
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
        self.app.show_tab("home")
        tabs = self.app.main_tabs
        if tabs._launching or tabs._addon_busy:
            return
        if not self.ready:
            (tabs.open_server_picker if self.selected_build else self.pick)()
            return
        self.launch_status.configure(text="Подготовка игры…")
        tabs.start_launch()
        tabs.sync_launch_bar()

    def downloads(self):
        self.app.show_tab("addons" if self.app.main_tabs._addon_busy else "play")

    def sync_profile(self, version, server):
        cfg, tabs = self.app.config_data, self.app.main_tabs
        selected = version and (version.key or cfg.get("desktop_default_selected"))
        title = version.title if selected else ""
        update_widget(self.selected, text=(title[:22] + "…" if len(title) > 23 else title) or "Профиль не выбран")
        update_widget(self.detail, text=cfg["active_nick"] if title else "Выберите сборку для запуска")
        from launch_picker import short_label
        update_widget(self.build_choice, text=short_label(title, 18) if title else "Не выбрано")
        update_widget(self.server_choice, text=short_label(server.title, 22) if server else "Недоступен")
        selection = (cfg.get("active_game_profile"), cfg.get("selected_server_host"), bool(title))
        if getattr(self, "_last_selection", None) != selection:
            self.launch_status.configure(text="")
            self._last_selection = selection
        self.selected_build = bool(title)
        self.ready = bool(title and server)
        state = "disabled" if tabs._launching or tabs._addon_busy else "normal"
        update_widget(self.build_choice, state=state)
        update_widget(self.server_choice, state=state)
        update_widget(self.start, state=state, text="Запуск…" if tabs._launching else
                             "Играть" if self.ready else "Выбрать сервер" if title else "Выбрать версию")
        update_widget(self.meta[0], text=version.subtitle[:26] if title else "Minecraft и загрузчик —")
        update_widget(self.meta[1], text=f"Память {cfg['ram_gb']} ГБ" if title else "Память —")
        ready = bool(self.ready and not tabs._launching and not tabs._addon_busy)
        update_widget(self.play, state="normal" if ready else "disabled", fg_color=BLUE if ready else SOFT)
