import time
import threading
import customtkinter as ctk
from launcher_icons import icon
from desktop_shell import update_widget
from config import SERVER_HOST, GAME_VERSION, MODLOADER
from launch_picker import (Choice, profile_rows, server_rows, direct_version_rows, supported_loader_versions, loader_rows,
                           short_label, open_picker, ensure_quick_profile)
from game_engine import run_minecraft
from features import search_modrinth_shaders, install_modrinth_shader
from addon_manager import (search_modrinth_mods, install_modrinth_mod, list_installed_mods,
                           remove_installed_mod, list_resourcepacks, list_shaders, installed_minecraft_versions)
from tkinter import messagebox
from tkinter import simpledialog
from server_catalog import list_servers, add_server, remove_server, toggle_favorite, check_server
from pathlib import Path
from profile_manager import list_profiles
from catalog_bridge import merge_servers
from project_services import project_url
from ranking_service import load_ranking, load_ranking_images, compose_ranking_artwork


class MainAndAddonsTabs:
    def __init__(self, app):
        self.app = app
        self.max_progress = 100
        self._launching = False
        self._mod_search_generation = 0
        self._shader_search_generation = 0
        self._addon_busy = False
        self._server_check_generation = 0


    def active_game_dir(self):
        profile_id = self.app.config_data.get("active_game_profile")
        if profile_id:
            profile = next((p for p in list_profiles() if p["id"] == profile_id), None)
            if profile:
                return profile["game_dir"]
        from config import GAME_DIR
        return GAME_DIR

    # --- ВКЛАДКА 1: ИГРАТЬ, РЕЙТИНГ СЕРВЕРОВ ---
    def build_play_tab(self, parent):
        import tkinter as tk
        from PIL import ImageTk
        from config import resource_path
        from launcher_background import load_launcher_background, render_launcher_background
        layout = ctk.CTkFrame(parent, fg_color="transparent")
        layout.pack(fill="both", expand=True, padx=8, pady=8)
        layout.grid_propagate(False)
        full_wallpaper = getattr(self.app,"wallpaper",None) is not None
        if full_wallpaper:
            self.app.add_wallpaper_surface(layout)
        hero = ctk.CTkFrame(layout, fg_color=("#D9F0FF", "#203e56"), corner_radius=12)
        ranking = ctk.CTkFrame(layout, fg_color=("#F4FAFE", "#101e2c"), corner_radius=12)
        if full_wallpaper:
            self.app.add_wallpaper_surface(hero)
            self.app.add_wallpaper_surface(ranking, "#F3F8FC", 0.64)
        ctk.CTkButton(hero, text="Найти сервер", command=lambda: self.app.show_tab("servers")).pack(side="bottom", anchor="e", padx=8, pady=6)
        canvas = None
        if not full_wallpaper:
            canvas = tk.Canvas(hero, width=1, height=1, bg="#D9F0FF", highlightthickness=0, borderwidth=0)
            canvas.pack(fill="both", expand=True, padx=4, pady=4)
            image_item = canvas.create_image(0, 0, anchor="center")
        rank_header = ctk.CTkFrame(ranking, fg_color="transparent")
        rank_header.pack(fill="x", padx=8, pady=(5, 2))
        if full_wallpaper:
            self.app.add_wallpaper_surface(rank_header, "#F3F8FC", 0.72)
        ctk.CTkLabel(rank_header, text="ТОП серверов", text_color=("#24577D", "#a9dfff"), font=("Arial", 15, "bold")).pack(side="left")
        ctk.CTkButton(rank_header, text="", image=icon("refresh", 15, "solid"), width=30, height=25, command=self.refresh_ranking).pack(side="right")
        ctk.CTkButton(rank_header, text="Все", width=46, height=25, command=lambda: self.app.show_tab("servers")).pack(side="right", padx=4)
        self.ranking_status = ctk.CTkLabel(ranking, text="Загрузка рейтинга…", text_color=("#58788F", "#afc5d5"), font=("Arial", 10), height=16)
        self.ranking_status.pack(anchor="w", padx=9, pady=(0,2))
        self.ranking_box = ctk.CTkScrollableFrame(ranking, width=1, height=1, fg_color=("#F4FAFE", "#101e2c"))
        self.ranking_box.pack(fill="both", expand=True, padx=5, pady=(0, 5))
        if full_wallpaper:
            self._ranking_wallpaper = self.app.add_wallpaper_surface(self.ranking_box, "#F3F8FC", 0.70)
        self._hero_source = None
        self._hero_loaded = False
        self._hero_branded = False
        self._hero_size = None
        self._hero_pending = None
        mode = None

        def render():
            self._hero_pending = None
            nonlocal mode
            if not layout.winfo_ismapped():
                return
            wide = layout.winfo_width() >= 700
            if mode != wide:
                mode = wide
                hero.grid_forget()
                ranking.grid_forget()
                for i in (0, 1):
                    layout.grid_columnconfigure(i, weight=0, uniform="")
                    layout.grid_rowconfigure(i, weight=0, uniform="")
                layout.grid_columnconfigure(0, weight=3 if wide else 1, uniform="cols" if wide else "")
                layout.grid_rowconfigure(0, weight=1, uniform="rows" if not wide else "")
                if wide:
                    layout.grid_columnconfigure(1, weight=2, uniform="cols")
                else:
                    layout.grid_rowconfigure(1, weight=1, uniform="rows")
                hero.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)
                ranking.grid(row=0 if wide else 1, column=1 if wide else 0, sticky="nsew", padx=4, pady=4)
                schedule_render()
                return
            if canvas is None:
                return
            width, height = canvas.winfo_width(), canvas.winfo_height()
            if min(width, height) < 10:
                return
            if not self._hero_loaded:
                self._hero_source, self._hero_branded = load_launcher_background(
                    self.app.config_data.get("bg_path"), resource_path
                )
                self._hero_loaded = True
                if self._hero_source is None:
                    canvas.itemconfigure(image_item, image="")
                    self._hero_image = None
            if self._hero_source is not None and self._hero_size != (width, height):
                fitted = render_launcher_background(
                    self._hero_source, (width, height), branded=self._hero_branded
                )
                self._hero_image = ImageTk.PhotoImage(fitted, master=canvas)
                self._hero_size = (width, height)
                canvas.coords(image_item, width / 2, height / 2)
                canvas.itemconfigure(image_item, image=self._hero_image)

        def schedule_render(event=None):
            if self._hero_pending is not None:
                layout.after_cancel(self._hero_pending)
            self._hero_pending = layout.after(70, render)

        layout.bind("<Configure>", schedule_render)
        layout.bind("<Map>", schedule_render)
        if canvas is not None:
            canvas.bind("<Configure>", schedule_render)
        layout.after_idle(schedule_render)

        def refresh_background():
            self._hero_loaded = False
            self._hero_source = None
            self._hero_size = None
            schedule_render()
        self.refresh_background = refresh_background
        self.refresh_ranking()

    def build_launch_bar(self, parent):
        bar = ctk.CTkFrame(parent, fg_color=("#FFFFFF", "#182c3d"), corner_radius=14, border_width=1, border_color=("#D4E7F2", "#304b60"))
        self.full_launch_bar = bar
        bar.grid(row=2, column=0, sticky="ew", padx=14, pady=(0, 8))
        if getattr(self.app, "wallpaper", None) is not None:
            self.app.add_wallpaper_surface(bar, "#F3F8FC", 0.88)
        row = ctk.CTkFrame(bar, fg_color="transparent")
        row.pack(fill="x", padx=10, pady=(7, 3))
        row.grid_columnconfigure(0, weight=1, minsize=112)
        row.grid_columnconfigure(1, weight=2, minsize=170)
        row.grid_columnconfigure(2, weight=2, minsize=170)
        self.current_nick_label = ctk.CTkLabel(row, text="")
        for column, title in enumerate(("Аккаунт", "Версия Minecraft", "Сервер")):
            ctk.CTkLabel(row, text=title, text_color=("#58788F", "#afc5d5"),
                         font=("Arial", 11), anchor="w").grid(row=0, column=column, sticky="ew", padx=4)
        self.account_choice = ctk.CTkOptionMenu(row, values=["Player"], width=112,
                                                command=self.choose_account)
        self.account_choice.grid(row=1, column=0, sticky="ew", padx=4)
        style = dict(height=39, fg_color=("#F4FAFE", "#101e2c"), hover_color=("#C8E8FA", "#315470"),
                     text_color=("#17364D", "#e7f4ff"), anchor="w", corner_radius=9, border_width=1,
                     border_color=("#D4E7F2", "#304b60"), font=("Arial", 13, "bold"))
        self.profile_choice = ctk.CTkButton(row, text="Версия 1.21.11", image=icon("down", 14), compound="right", width=170,
                                            command=self.open_version_picker, **style)
        self.profile_choice.grid(row=1, column=1, sticky="ew", padx=4)
        self.server_choice = ctk.CTkButton(row, text="Без сервера", image=icon("down", 14), compound="right", width=170,
                                           command=self.open_server_picker, **style)
        self.server_choice.grid(row=1, column=2, sticky="ew", padx=4)
        self.play_button = ctk.CTkButton(row, text="ИГРАТЬ", width=124, height=42,
            fg_color="#287EAE", hover_color="#216C99", font=("Arial", 18, "bold"),
            command=self.start_launch)
        self.play_button.grid(row=0, column=3, rowspan=2, padx=(8, 4), sticky="ns")
        target = ctk.CTkFrame(bar, fg_color="transparent")
        target.pack(fill="x", padx=12)
        self.target_label = ctk.CTkLabel(target, text="", text_color=("#58788F", "#afc5d5"),
                                         anchor="w", wraplength=420)
        self.target_label.pack(side="left", fill="x", expand=True)
        ctk.CTkButton(target, text="Сборки", width=65, height=26,
            command=lambda: self.app.show_tab("accounts")).pack(side="right", padx=3)
        ctk.CTkButton(target, text="Каталог", width=65, height=26,
            command=lambda: self.app.show_tab("servers")).pack(side="right", padx=3)
        ctk.CTkButton(target, text="История", width=65, height=26,
            command=self.show_connection_history).pack(side="right", padx=3)
        status = ctk.CTkFrame(bar, fg_color="transparent")
        status.pack(fill="x", padx=14, pady=(3, 0))
        self.status_label = ctk.CTkLabel(status, text="Готов к запуску", text_color=("#58788F", "#afc5d5"),
                                         wraplength=580, anchor="w", justify="left")
        self.status_label.pack(side="left", fill="x", expand=True)
        self.percent_label = ctk.CTkLabel(status, text="0%", font=("Arial", 11, "bold"), text_color=("#287EAE", "#85d4ff"))
        self.percent_label.pack(side="right", padx=4)
        self.progress_bar = ctk.CTkProgressBar(bar, height=6, fg_color=("#E1EFF7", "#203e56"), progress_color="#287EAE")
        self.progress_bar.set(0)
        self.progress_bar.pack(fill="x", padx=14, pady=(2, 4))
        self.memory_label = ctk.CTkLabel(bar, text="", anchor="w", text_color=("#58788F", "#afc5d5"),
                                        font=("Arial", 11), wraplength=650, justify="left")
        self.memory_label.pack(fill="x", padx=14, pady=(0, 7))
        self.sync_launch_bar()
        self.refresh_memory_status()

    def refresh_memory_status(self):
        if self.app._closing:
            return
        try:
            import psutil
            from memory_manager import memory_status
            memory = psutil.virtual_memory()
            status = memory_status(memory.available, memory.total)
            detail = f"ОЗУ: свободно {status['available_mib']} МБ · нужно {status['required_mib']} МБ"
            if status["shortfall_mib"]:
                detail += f" · освободите {status['shortfall_mib']} МБ"
            elif status["low_memory_mode"]:
                detail += " · облегчённый режим (возможны задержки)"
            update_widget(self.memory_label, text=detail, text_color=("#A34450", "#ff9999") if status["shortfall_mib"] else ("#58788F", "#afc5d5"))
        except Exception:
            update_widget(self.memory_label, text="Не удалось проверить доступную память", text_color=("#58788F", "#afc5d5"))
        self.app.after(5000, self.refresh_memory_status)

    def _server_picker_rows(self):
        return server_rows(list_servers(), [
            {"name": "Shining Sparks RPG", "address": SERVER_HOST},
            *getattr(self, "_public_servers", []),
        ], self.app.config_data.get("selected_server_host") or "")

    def sync_launch_bar(self):
        if not hasattr(self, "account_choice"):
            return
        cfg = self.app.config_data
        update_widget(self.account_choice, values=cfg["profiles"])
        if self.account_choice.get() != cfg["active_nick"]:
            self.account_choice.set(cfg["active_nick"])
        versions = profile_rows(list_profiles(), GAME_VERSION, MODLOADER)
        active = cfg.get("active_game_profile") or ""
        version = next((p for p in versions if p.key == active), None)
        desktop = getattr(self.app, "desktop", None)
        update_widget(self.profile_choice, text=short_label(version.title if version else "Сборка не найдена", 23))
        selected = next((s for s in self._server_picker_rows() if s.selected), None)
        if desktop is not None:
            desktop.sync_profile(version, selected)
        update_widget(self.server_choice, text=short_label(selected.title if selected else "Без сервера", 23))
        update_widget(self.target_label, text=selected.subtitle if selected and selected.key else "Запуск без быстрого подключения")

    def choose_account(self, value):
        if self._launching or self._addon_busy:
            self.sync_launch_bar()
            return
        from config import save_config
        self.app.config_data["active_nick"] = value
        save_config(self.app.config_data)

    def choose_build(self, value):
        if self._launching or self._addon_busy:
            return
        from config import save_config
        if value and not any(p["id"] == value for p in list_profiles()):
            messagebox.showerror("Версия Minecraft", "Сборка больше не существует.", parent=self.app)
            return
        self.app.config_data["active_game_profile"] = value
        self.app.config_data["desktop_default_selected"] = not value
        save_config(self.app.config_data)
        self.sync_launch_bar()

    def open_version_picker(self):
        if self._launching or self._addon_busy:
            return
        from game_engine import get_available_versions
        active = self.app.config_data.get("active_game_profile") or ""
        profiles = list_profiles()
        entries = list(getattr(self, "_version_catalog", []))
        supported = dict(getattr(self, "_loader_catalog", {}))
        def choices():
            return direct_version_rows(profiles, entries, supported, GAME_VERSION, MODLOADER, active)

        def choose(item):
            if self._launching or self._addon_busy:
                return
            try:
                key = (ensure_quick_profile(item.version, item.loader, GAME_VERSION, MODLOADER,
                                            self.app.config_data.get("ram_gb", 4))
                       if item.version else item.key)
                self.choose_build(key)
                self.status_label.configure(text=f"Выбрано: {item.title}. Нажмите ИГРАТЬ.")
            except (ValueError, OSError) as exc:
                messagebox.showerror("Версия Minecraft", str(exc), parent=self.app)

        window, set_rows = open_picker(
            self.app, "Выбрать версию Minecraft", choices(), choose,
            notice="Выберите версию одним нажатием. Загружаем каталог…")
        def update(entries_result, loader, versions, error):
            if self.app._closing or not window.winfo_exists():
                return
            if loader is None and not error:
                entries[:] = entries_result
                self._version_catalog = list(entries)
            elif loader is not None and not error:
                supported[loader] = versions
                self._loader_catalog = dict(supported)
            pending.discard(loader)
            if error:
                failed.append(loader)
            notice = "Выберите версию и нажмите ИГРАТЬ. Файлы установятся автоматически."
            if pending:
                notice += " Обновляем каталог…"
            elif failed:
                notice += " Часть каталога недоступна; сохранённые варианты остались."
            set_rows(choices(), notice)

        pending = {None, "fabric", "forge", "neoforge", "quilt"}
        failed = []
        def worker(loader):
            try:
                result = get_available_versions() if loader is None else supported_loader_versions(loader)
                error = False
            except Exception:
                result, error = [], True
            self.app.dispatch_ui(lambda: update(result if loader is None else [],
                                                loader, result, error))
        for loader in (None, "fabric", "forge", "neoforge", "quilt"):
            threading.Thread(target=worker, args=(loader,), daemon=True).start()

    def open_loader_picker(self, version, server=None):
        if self._launching or self._addon_busy:
            return
        def choose(item):
            from config import save_config
            try:
                if server is None:
                    profile_id = ensure_quick_profile(version, item.key, GAME_VERSION, MODLOADER,
                        self.app.config_data.get("ram_gb", 4))
                    self.choose_build(profile_id)
                else:
                    from profile_manager import ensure_server_profile
                    profile = ensure_server_profile(server["address"], version, item.key,
                        self.app.config_data.get("ram_gb", 4))
                    self.app.config_data["active_game_profile"] = profile["id"]
                    self.connect_server(server["address"])
                    self.display_status(f"Сборка сервера: {version} · {item.title}. Нажмите ИГРАТЬ.")
            except (ValueError, OSError) as exc:
                messagebox.showerror("Игровая сборка", str(exc), parent=self.app)
        open_picker(self.app, f"Загрузчик · Minecraft {version}", loader_rows(), choose,
                    notice="Установка выбранного загрузчика проверяется перед запуском.")

    def open_server_picker(self):
        if self._launching or self._addon_busy:
            return
        open_picker(self.app, "Выбрать сервер", self._server_picker_rows(),
                    lambda item: self.connect_server(item.key),
                    action_text="Добавить сервер",
                    action=self.add_and_select_server,
                    notice="Выбор сервера сохраняет текущую игровую сборку. Для отдельной сборки используйте «Сборка» в каталоге.")

    def refresh_ranking(self):
        if self.app._closing or getattr(self, "_ranking_loading", False):
            return
        timer = getattr(self, "_ranking_timer", None)
        if timer is not None:
            self.app.after_cancel(timer)
            self._ranking_timer = None
        self._ranking_loading = True
        def worker():
            try:
                rows, message = load_ranking()
                images = load_ranking_images(rows)
            except Exception:
                rows, message, images = [], "Рейтинг временно недоступен", {}
            def render():
                self._ranking_loading = False
                if self.app._closing:
                    return
                self._public_servers = rows
                if hasattr(self, 'servers_status'):
                    update_widget(self.servers_status, text=message)
                    self.refresh_servers()
                else:
                    self.sync_launch_bar()
                update_widget(self.ranking_status, text=message)
                self._update_ranking(rows[:10], images)
                self._ranking_timer = self.app.after(60000, self.refresh_ranking)
            self.app.dispatch_ui(render)
        threading.Thread(target=worker, daemon=True).start()

    def _update_ranking(self, rows, images):
        # The artwork cache may refresh independently of the catalog.
        layout = [(r["rank"], r.get("id"), r["name"], r["address"], r.get("version"),
                   images.get(r["rank"], (None, None))) for r in rows]
        if getattr(self, "_ranking_layout", None) != layout:
            self._clear_list(self.ranking_box)
            self._ranking_stats = [self._add_ranking_card(r, *images.get(r["rank"], (None, None)))
                                   for r in rows]
            if not rows:
                ctk.CTkLabel(self.ranking_box, text="Нет доступных серверов",
                             text_color=("#58788F", "#afc5d5"), wraplength=200).pack(pady=12)
            self._ranking_layout = layout
        for item, (points, presence) in zip(rows, self._ranking_stats):
            self._rank_status(item, points, presence)

    @staticmethod
    def _rank_status(item, score, presence):
        points = item['rating_points'] if item['rating_points'] is not None else "—"
        online = f"{item['players_online'] if item['players_online'] is not None else '?'}/{item['players_max'] if item['players_max'] is not None else '?'} онлайн" if item['online'] else "Оффлайн" if item['online'] is False else "Неизвестно"
        status = "online" if item["online"] else "offline" if item["online"] is False else "unknown"
        color = "#21865C" if item['online'] else "#B85B65" if item['online'] is False else "#58788F"
        update_widget(score, text=f"{points} б.")
        update_widget(presence, text=online, text_color=color, image=icon("status", 10, status))

    def _add_ranking_card(self, item, logo, banner=None):
        card = ctk.CTkFrame(self.ranking_box, fg_color=("#FFFFFF", "#182c3d"), corner_radius=9,
                            border_width=1, border_color=("#CFE4F2", "#304b60"))
        card.pack(fill="x", pady=2, padx=2)
        # One 49px artwork row replaces the separate banner and logo sections.
        art = compose_ranking_artwork(logo, banner)
        header = ctk.CTkFrame(card, fg_color=("#D9F0FF", "#203e56"), corner_radius=6, height=49)
        header.pack(fill="x", padx=4, pady=(4, 1))
        header.pack_propagate(False)
        artwork = ctk.CTkLabel(header, text="", height=49)
        artwork.pack(fill="both", expand=True)
        from PIL import ImageOps, Image
        last_size = None
        def fit_artwork(event=None):
            nonlocal last_size
            width = max(1, artwork.winfo_width())
            if width < 40 or width == last_size:
                return
            last_size = width
            # Fit to the actual card width; preserve the logo's square proportions.
            height = 49
            source = ImageOps.contain(art, (width * 2, height * 2), Image.Resampling.LANCZOS)
            image = ctk.CTkImage(light_image=source,
                                 size=(max(1, source.width // 2), max(1, source.height // 2)))
            artwork.configure(image=image)
            artwork.image = image
        artwork.bind("<Configure>", fit_artwork)
        artwork.after_idle(fit_artwork)
        line = ctk.CTkFrame(card, fg_color="transparent")
        line.pack(fill="x", padx=6, pady=(0,0))
        ctk.CTkLabel(line, text=f"#{item['rank']}  {short_label(item['name'], 28)}",
                     font=("Arial", 12, "bold"), text_color=("#24577D", "#a9dfff"), anchor="w", height=18).pack(side="left", fill="x", expand=True)
        score = ctk.CTkLabel(line, text="", font=("Arial", 10), text_color=("#58788F", "#afc5d5"), height=18)
        score.pack(side="right")
        detail = ctk.CTkFrame(card, fg_color="transparent")
        detail.pack(fill="x", padx=6, pady=(0,0))
        ctk.CTkLabel(detail, text=short_label(item.get("address", ""), 30),
                     font=("Arial", 10), text_color=("#58788F", "#afc5d5"), anchor="w", height=16).pack(side="left", fill="x", expand=True)
        presence = ctk.CTkLabel(detail, text="", compound="left", font=("Arial", 10), height=16)
        presence.pack(side="right")
        buttons = ctk.CTkFrame(card, fg_color="transparent")
        buttons.pack(fill="x", padx=4, pady=(1,4))
        ctk.CTkButton(buttons, text="Играть", width=60, height=24, fg_color="#438FBE",
                      hover_color=("#287EAE", "#85d4ff"), command=lambda: self.select_ranked_server(item)).pack(side="left", fill="x", expand=True, padx=2)
        try:
            server_page = project_url("server", item.get("id"))
        except ValueError:
            server_page = None
        if server_page:
            ctk.CTkButton(buttons, text="Голосовать", width=74, height=24, fg_color=("#D9F0FF", "#203e56"),
                          hover_color=("#C8E8FA", "#315470"), text_color=("#24577D", "#a9dfff"),
                          command=lambda: self.app.desktop.open_page(server_page, "server")).pack(side="left", padx=2)
        if item.get("version"):
            ctk.CTkLabel(buttons, text=short_label(item["version"], 12), font=("Arial", 10),
                         text_color=("#58788F", "#afc5d5"), height=20).pack(side="right", padx=2)

        return score, presence

    def select_ranked_server(self, item):
        self.select_smart_server(item)

    def select_smart_server(self, item):
        if self._launching or self._addon_busy:
            return
        from server_version import exact_version
        hint = item.get("version") or ""
        version = exact_version(hint)
        if version is None:
            version = simpledialog.askstring("Версия Minecraft", f"Сервер сообщает: {hint or 'не указана'}. Введите совместимую версию Minecraft:", parent=self.app)
            if version is None:
                return
            version = exact_version(version)
            if version is None:
                messagebox.showerror("Версия Minecraft", "Укажите одну точную версию Minecraft.")
                return
        self.open_loader_picker(version, server=item)

    def update_status(self, text):
        self.app.dispatch_ui(lambda: self.display_status(text))

    def display_status(self, text):
        self.status_label.configure(text=text)
        if getattr(self.app, "desktop", None):
            self.app.desktop.launch_status.configure(text=short_label(str(text), 64))

    def set_max_progress(self, max_val):
        self.app.dispatch_ui(lambda value=max_val: setattr(self, "max_progress", value if value > 0 else 1))

    def update_progress(self, current_val):
        self.app.dispatch_ui(lambda value=current_val: self._render_progress(value))

    def _render_progress(self, value):
        ratio = min(max(value / self.max_progress, 0.0), 1.0)
        self.progress_bar.set(ratio)
        self.percent_label.configure(text=f"{int(ratio * 100)}%")

    def monitor_loop(self):
        while not self.app._closing:
            try:
                # Optional server monitoring must not prevent the desktop shell from starting.
                from mcstatus import JavaServer
                status = JavaServer.lookup(SERVER_HOST).status()
                self.app.dispatch_ui(lambda online=status.players.online, maximum=status.players.max: self._set_server_status(True, online, maximum))
            except Exception:
                self.app.dispatch_ui(lambda: self._set_server_status(False, 0, 0))
            for _ in range(30):
                if self.app._closing:
                    return
                time.sleep(1)

    def _set_server_status(self, online, count, maximum):
        update_widget(self.status_dot, text_color="#2ECC71" if online else "#E74C3C")
        update_widget(self.online_label, text=f"Онлайн: {count} / {maximum}" if online else "Сервер оффлайн")

    def start_launch(self):
        if self._launching:
            return
        if self._addon_busy:
            self.update_status("Дождитесь завершения установки дополнений.")
            return
        self._launching = True
        self.play_button.configure(state="disabled")
        self.account_choice.configure(state="disabled")
        self.profile_choice.configure(state="disabled")
        self.server_choice.configure(state="disabled")
        self.update_progress(0)
        callbacks = {"setStatus": self.update_status, "setProgress": self.update_progress, "setMax": self.set_max_progress}
        try:
            threading.Thread(
                target=run_minecraft,
                args=(dict(self.app.config_data), callbacks, self._launch_finished),
                daemon=True
            ).start()
        except RuntimeError:
            self._restore_launch_button()
            self.update_status("Не удалось запустить игровой процесс. Повторите попытку.")

    def _launch_finished(self):
        self.app.dispatch_ui(self._restore_launch_button)

    def _restore_launch_button(self):
        self._launching = False
        self.play_button.configure(state="normal")
        self.account_choice.configure(state="normal")
        self.profile_choice.configure(state="normal")
        self.server_choice.configure(state="normal")
        self.sync_launch_bar()

    # --- ВКЛАДКА 2: МОДЫ, ШЕЙДЕРЫ И РЕСУРСПАКИ ---
    def build_addons_tab(self, parent):
        ctk.CTkLabel(parent, text="Моды, шейдеры и ресурспаки", font=("Arial", 20, "bold")).pack(pady=(12, 6))
        self.addon_tabs = ctk.CTkTabview(parent, height=390, fg_color=("#F4FAFE", "#203e56"),
                                        segmented_button_selected_color="#176ba5")
        self.addon_tabs.pack(fill="both", expand=True, padx=14, pady=5)
        shaders_tab = self.addon_tabs.add("Шейдеры")
        mods_tab = self.addon_tabs.add("Моды")
        packs_tab = self.addon_tabs.add("Ресурспаки")
        versions_tab = self.addon_tabs.add("Версии")

        # Shaders
        shader_search = ctk.CTkFrame(shaders_tab, fg_color="transparent")
        shader_search.pack(fill="x", pady=6)
        self.shader_query = ctk.CTkEntry(shader_search, placeholder_text="Название шейдера, например BSL", width=300)
        self.shader_query.pack(side="left", padx=5)
        ctk.CTkButton(shader_search, text="Найти", width=90, command=self.refresh_shaders).pack(side="left", padx=5)
        self.addon_status = ctk.CTkLabel(shaders_tab, text="Шейдеры устанавливаются с проверкой SHA-512", text_color="gray")
        self.addon_status.pack(pady=2)
        self.shaders_list = ctk.CTkScrollableFrame(shaders_tab, fg_color=("#F4FAFE", "#101e2c"))
        self.shaders_list.pack(fill="both", expand=True, padx=5, pady=5)
        self._shaders_started = False

        # Mods
        mod_search = ctk.CTkFrame(mods_tab, fg_color="transparent")
        mod_search.pack(fill="x", pady=6)
        self.mod_query = ctk.CTkEntry(mod_search, placeholder_text="Поиск модов на Modrinth", width=245)
        self.mod_query.pack(side="left", padx=4)
        self.mod_loader = ctk.CTkOptionMenu(mod_search, values=["fabric", "forge", "neoforge", "quilt"], width=110)
        self.mod_loader.pack(side="left", padx=4)
        ctk.CTkButton(mod_search, text="Найти", width=75, command=self.refresh_mods).pack(side="left", padx=4)
        ctk.CTkButton(mod_search, text="Мои моды", width=90, command=self.refresh_installed_mods).pack(side="left", padx=4)
        self.mods_status = ctk.CTkLabel(mods_tab, text="Выберите загрузчик, совместимый с вашей сборкой Minecraft", text_color="gray")
        self.mods_status.pack(pady=2)
        self.mods_list = ctk.CTkScrollableFrame(mods_tab, fg_color=("#F4FAFE", "#101e2c"))
        self.mods_list.pack(fill="both", expand=True, padx=5, pady=5)
        self.refresh_installed_mods()

        # Resource packs
        ctk.CTkLabel(packs_tab, text="Установленные ресурспаки в папке resourcepacks", text_color="gray").pack(pady=6)
        ctk.CTkButton(packs_tab, text="Обновить список", command=self.refresh_resourcepacks).pack(pady=4)
        self.packs_list = ctk.CTkScrollableFrame(packs_tab, fg_color=("#F4FAFE", "#101e2c"))
        self.packs_list.pack(fill="both", expand=True, padx=5, pady=5)
        self.refresh_resourcepacks()

        # Versions
        ctk.CTkLabel(versions_tab, text="Установленные версии Minecraft", text_color="gray").pack(pady=6)
        ctk.CTkButton(versions_tab, text="Обновить список версий", command=self.refresh_versions).pack(pady=4)
        self.versions_list = ctk.CTkScrollableFrame(versions_tab, fg_color=("#F4FAFE", "#101e2c"))
        self.versions_list.pack(fill="both", expand=True, padx=5, pady=5)
        self.refresh_versions()

    def active_profile_meta(self):
        profile_id = self.app.config_data.get("active_game_profile")
        return next((p for p in list_profiles() if p["id"] == profile_id), {"minecraft_version": "1.21.11", "loader": "fabric"})

    # --- ВКЛАДКА 3: КАТАЛОГ СЕРВЕРОВ SPARKY ---
    def build_servers_tab(self, parent):
        ctk.CTkLabel(parent, text="Sparky Monitoring · Серверы", font=("Arial", 21, "bold")).pack(pady=(16, 4))
        ctk.CTkLabel(parent, text="Избранные серверы и проверка Java-онлайна", text_color=("#58788F", "#afc5d5")).pack(pady=(0, 10))
        controls = ctk.CTkFrame(parent, fg_color="transparent")
        controls.pack(fill="x", padx=16, pady=5)
        for column in range(3):
            controls.grid_columnconfigure(column, weight=1, uniform="server-controls")
        buttons = [
            ("Добавить сервер", "plus", self.add_server_dialog),
            ("Все серверы", "monitoring", self.show_all_servers),
            ("Избранное", "star", self.show_favorite_servers),
            ("Каталог Sparky", "search", self.refresh_public_catalog),
            ("Обновить список", "refresh", self.refresh_servers),
            ("Открыть сайт", "forward", lambda: self.app.desktop.web("home")),
        ]
        for index, (label, glyph, action) in enumerate(buttons):
            ctk.CTkButton(controls, text=label, image=icon(glyph, 16, "solid" if index == 0 else None), width=100, height=32, command=action,
                          fg_color="#287EAE" if index == 0 else ("#D9F0FF", "#203e56"),
                          text_color="#FFFFFF" if index == 0 else ("#24577D", "#a9dfff"),
                          hover_color="#216C99" if index == 0 else ("#C8E8FA", "#315470")).grid(
                row=index//3, column=index%3, sticky="ew", padx=3, pady=3)
        self.server_search = ctk.CTkEntry(parent, placeholder_text="Поиск по названию или адресу сервера…")
        self.server_search.pack(fill="x", padx=18, pady=(2, 5))
        self.server_search.bind("<KeyRelease>", lambda _event: self.refresh_servers())
        self.servers_status = ctk.CTkLabel(parent, text="Каталог Sparky Monitoring и локальное избранное.", text_color=("#58788F", "#afc5d5"), wraplength=720)
        self.servers_status.pack(fill="x", padx=18, pady=4)
        self.servers_list = ctk.CTkScrollableFrame(parent, fg_color=("#F4FAFE", "#101e2c"))
        self.servers_list.pack(fill="both", expand=True, padx=16, pady=10)
        self._public_servers = getattr(self, "_public_servers", [])
        self._catalog_loading = False
        self.refresh_servers()

    def refresh_public_catalog(self):
        self.refresh_ranking()

    def show_favorite_servers(self):
        self._favorites_only = True
        self.refresh_servers()

    def show_all_servers(self):
        self._favorites_only = False
        self.refresh_servers()

    def add_and_select_server(self):
        if self._launching or self._addon_busy:
            return
        self.add_server_dialog(on_added=lambda item: self.connect_server(item["address"]))

    def add_server_dialog(self, on_added=None):
        if self._launching or self._addon_busy:
            return
        window = ctk.CTkToplevel(self.app)
        window.title("Добавить сервер")
        window.geometry("440x310")
        window.minsize(360, 310)
        window.configure(fg_color=("#F4FAFE", "#101e2c"))
        window.transient(self.app)
        ctk.CTkLabel(window, text="Добавить сервер", font=("Arial", 19, "bold"),
                     text_color=("#24577D", "#a9dfff")).pack(anchor="w", padx=20, pady=(16, 8))
        fields = ctk.CTkFrame(window, fg_color=("#FFFFFF", "#182c3d"), corner_radius=12)
        fields.pack(fill="both", expand=True, padx=16, pady=(0, 6))
        ctk.CTkLabel(fields, text="Адрес сервера", anchor="w", text_color=("#17364D", "#e7f4ff")).pack(fill="x", padx=14, pady=(9, 2))
        address = ctk.CTkEntry(fields, placeholder_text="play.example.net:25565", height=36)
        address.pack(fill="x", padx=14)
        ctk.CTkLabel(fields, text="Название (необязательно)", anchor="w", text_color=("#58788F", "#afc5d5")).pack(fill="x", padx=14, pady=(8, 2))
        name = ctk.CTkEntry(fields, placeholder_text="Мой сервер", height=36)
        name.pack(fill="x", padx=14)
        error = ctk.CTkLabel(fields, text="", wraplength=320, justify="left", text_color=("#BA4054", "#ff9999"))
        error.pack(fill="x", padx=14, pady=(5, 6))
        def close():
            if window.winfo_exists():
                window.destroy()
        def submit(*_):
            if self._launching or self._addon_busy:
                return
            host = address.get().strip()
            try:
                added = add_server(name.get().strip() or host, host)
            except (ValueError, OSError) as exc:
                error.configure(text=str(exc))
                return
            close()
            self.refresh_servers()
            if on_added:
                on_added(added)
        footer = ctk.CTkFrame(window, fg_color="transparent")
        footer.pack(fill="x", padx=16, pady=(4, 12))
        ctk.CTkButton(footer, text="Отмена", width=95, fg_color=("#D9F0FF", "#203e56"),
                      text_color=("#24577D", "#a9dfff"), hover_color="#C5E5FA", command=close).pack(side="left")
        ctk.CTkButton(footer, text="Добавить и выбрать" if on_added else "Добавить",
                      fg_color="#287EAE", hover_color="#216C99", command=submit).pack(side="right")
        window.bind("<Return>", submit)
        window.bind("<Escape>", lambda _event: close())
        window.protocol("WM_DELETE_WINDOW", close)
        def activate():
            if not window.winfo_exists():
                return
            if not window.winfo_viewable():
                window.after(40, activate)
                return
            window.grab_set()
            address.focus_set()
        window.after(40, activate)

    def refresh_servers(self):
        if not hasattr(self, "servers_list"):
            return
        self._favorites_only = getattr(self, "_favorites_only", False)
        self.sync_launch_bar()
        rows = merge_servers(list_servers(), [{"name": "Shining Sparks RPG", "address": SERVER_HOST}, *getattr(self, "_public_servers", [])])
        query = self.server_search.get().strip().casefold() if hasattr(self, "server_search") else ""
        if getattr(self, "_favorites_only", False):
            rows = [row for row in rows if row.get("favorite")]
        if query:
            rows = [row for row in rows if query in row.get("name", "").casefold() or query in row.get("address", "").casefold()]
        from server_version import parse_server_address
        try:
            active = parse_server_address(self.app.config_data.get("selected_server_host") or "")
        except ValueError:
            active = None
        rows.sort(key=lambda server: (parse_server_address(server["address"]) != active,
                                      not bool(server.get("favorite")), server["name"].casefold()))
        layout = active, tuple((s["address"], s["name"], s.get("favorite"), s.get("source"),
                                s.get("version")) for s in rows)
        if getattr(self, "_server_layout", None) == layout:
            for server, label in zip(rows, self._server_details):
                update_widget(label, text=self._server_detail(server))
            return
        self._clear_list(self.servers_list)
        self._server_details = []
        if not rows:
            ctk.CTkLabel(self.servers_list, text="Ничего не найдено. Добавьте сервер или измените поиск.").pack(pady=18)
        for server in rows:
            selected = parse_server_address(server["address"]) == active
            row = ctk.CTkFrame(self.servers_list, fg_color=("#EAF7FF", "#203e56") if selected else ("#FFFFFF", "#182c3d"),
                               corner_radius=12, border_width=1,
                               border_color=("#9BD2F2", "#416382") if selected else ("#D4E7F2", "#304b60"))
            row.pack(fill="x", padx=5, pady=4)
            info = ctk.CTkFrame(row, fg_color="transparent")
            info.pack(side="left", fill="x", expand=True, padx=10, pady=7)
            ctk.CTkLabel(info, image=icon("check", 16) if selected else None, compound="left", text=short_label(server["name"], 40), font=("Arial", 14, "bold"), anchor="w").pack(fill="x")
            detail = ctk.CTkLabel(info, text=self._server_detail(server), text_color=("#58788F", "#afc5d5"), anchor="w")
            detail.pack(fill="x")
            self._server_details.append(detail)
            ctk.CTkButton(row, text="Проверить", width=82, fg_color=("#F4FAFE", "#101e2c"), hover_color=("#C8E8FA", "#315470"), text_color=("#17364D", "#e7f4ff"), command=lambda a=server["address"]: self.check_server_async(a)).pack(side="right", padx=3)
            ctk.CTkButton(row, text="", image=icon("favorite" if server.get("favorite") else "star", 16, "solid"), width=38, command=lambda a=server["address"]: self._toggle_server_favorite(a)).pack(side="right", padx=3)
            ctk.CTkButton(row, text="Выбран" if selected else "Выбрать", width=80, fg_color="#287EAE", hover_color="#216C99", command=lambda a=server["address"]: self.connect_server(a)).pack(side="right", padx=3)
            ctk.CTkButton(row, text="Сборка", width=65, fg_color=("#D9F0FF", "#203e56"), text_color=("#24577D", "#a9dfff"), hover_color=("#C8E8FA", "#315470"), command=lambda item=server: self.select_smart_server(item)).pack(side="right", padx=3)
            if server.get("source") == "local":
                ctk.CTkButton(row, text="", image=icon("close", 15, "solid"), width=32, fg_color="#C65B67", command=lambda a=server["address"]: self._remove_server(a)).pack(side="right", padx=3)

        self._server_layout = layout

    @staticmethod
    def _server_detail(server):
        players = f" · {server.get('players_online', 0)}/{server.get('players_max') or '?'} игроков" if server.get("online") else ""
        version = " · " + server["version"] if server.get("version") else ""
        return server["address"] + players + version

    def check_server_async(self, address):
        self._server_check_generation += 1
        generation = self._server_check_generation
        self.servers_status.configure(text=f"Проверяем {address}…")
        def worker():
            try:
                result = check_server(address)
                text = f"{address}: онлайн {result['players']}/{result['maximum']} · задержка {result['latency']} мс"
            except Exception as exc:
                text = f"{address}: сервер недоступен. Проверьте адрес и соединение."
            def apply_result():
                if generation == self._server_check_generation:
                    self.servers_status.configure(text=text)
            self.app.dispatch_ui(apply_result)
        try:
            threading.Thread(target=worker, daemon=True).start()
        except RuntimeError:
            self.servers_status.configure(text="Не удалось начать проверку сервера. Повторите попытку.")

    def connect_server(self, address):
        if self._launching or self._addon_busy:
            return
        if address:
            from server_version import parse_server_address
            try:
                parse_server_address(address)
            except ValueError:
                messagebox.showerror("Сервер", "Некорректный адрес или порт сервера.")
                return
        self.app.config_data["selected_server_host"] = address
        from config import save_config
        save_config(self.app.config_data)
        self.app.show_tab("home")
        self.sync_launch_bar()
        self.status_label.configure(text=f"Выбран сервер {address}" if address else "Запуск без быстрого подключения")
        if address:
            from server_version import exact_version, parse_server_address
            for item in getattr(self, "_public_servers", []):
                try:
                    same = parse_server_address(item.get("address")) == parse_server_address(address)
                except ValueError:
                    continue
                hint = exact_version(item.get("version"))
                current = self.active_profile_meta().get("minecraft_version")
                if same and hint and hint != current:
                    self.display_status(f"Сервер сообщает версию {hint}; выбрана {current}. Проверьте совместимость.")
                    break

    def show_connection_history(self):
        """Show confirmed joins for the currently selected game profile."""
        from connection_history import load_connection_history
        history_path = Path(self.active_game_dir()) / "connection_history.json"
        entries = load_connection_history(history_path)

        window = ctk.CTkToplevel(self.app)
        window.title("Sparky Launcher · История подключений")
        window.geometry("500x520")
        window.minsize(420, 360)
        window.transient(self.app)

        ctk.CTkLabel(
            window,
            text="История подключений",
            font=("Arial", 20, "bold"),
            text_color=("#24577D", "#a9dfff"),
        ).pack(padx=16, pady=(16, 4))
        ctk.CTkLabel(
            window,
            text="Показываются только подключения с подтверждённым входом игрока.",
            text_color=("#58788F", "#afc5d5"),
            wraplength=440,
        ).pack(padx=16, pady=(0, 10))

        listing = ctk.CTkScrollableFrame(window, fg_color=("#F4FAFE", "#101e2c"))
        listing.pack(fill="both", expand=True, padx=12, pady=8)
        if not entries:
            ctk.CTkLabel(
                listing,
                text="Подтверждённых подключений пока нет.",
                text_color=("#58788F", "#afc5d5"),
            ).pack(padx=12, pady=24)
        else:
            for entry in entries:
                address = str(entry.get("address") or "").strip()
                if not address:
                    continue
                card = ctk.CTkFrame(listing, fg_color=("#FFFFFF", "#182c3d"), corner_radius=9)
                card.pack(fill="x", padx=4, pady=4)
                ctk.CTkLabel(
                    card, text=address, font=("Arial", 13, "bold"),
                    text_color=("#24577D", "#a9dfff"), anchor="w",
                ).pack(fill="x", padx=10, pady=(8, 2))
                details = " · ".join(filter(None, [
                    str(entry.get("minecraft_version") or ""),
                    str(entry.get("loader") or "").upper(),
                    str(entry.get("connected_at") or "").replace("T", " ")[:19],
                ]))
                ctk.CTkLabel(
                    card, text=details, text_color=("#58788F", "#afc5d5"), anchor="w",
                ).pack(fill="x", padx=10, pady=(0, 4))
                ctk.CTkButton(
                    card, text="Подключиться", width=120, height=28,
                    command=lambda host=address: (window.destroy(), self.connect_server(host)),
                ).pack(anchor="e", padx=8, pady=(0, 8))
        ctk.CTkButton(
            window, text="Закрыть", width=110,
            command=window.destroy,
        ).pack(pady=(0, 12))

    def _toggle_server_favorite(self, address):
        try:
            toggle_favorite(address)
        except KeyError:
            server = next((s for s in [{"name": "Shining Sparks RPG", "address": SERVER_HOST}, *self._public_servers] if s.get("address") == address), None)
            if server:
                add_server(server["name"], address)
        self.refresh_servers()

    def _remove_server(self, address):
        if messagebox.askyesno("Удалить сервер", f"Убрать {address} из избранного?"):
            remove_server(address); self.refresh_servers()

    def _clear_list(self, widget):
        for child in widget.winfo_children():
            if child is not getattr(self, "_ranking_wallpaper", None):
                child.destroy()

    def refresh_shaders(self):
        self._shaders_started = True
        self._clear_list(self.shaders_list)
        q = self.shader_query.get().strip()
        self._shader_search_generation += 1
        generation = self._shader_search_generation
        version = self.active_profile_meta()["minecraft_version"]
        game_dir = self.active_game_dir()
        threading.Thread(target=self._load_shaders_thread,
                         args=(q, version, game_dir, generation), daemon=True).start()

    def _load_shaders_thread(self, q, version, game_dir, generation):
        try:
            items = search_modrinth_shaders(q, version)
            def render():
                if generation != self._shader_search_generation or self.active_game_dir() != game_dir:
                    return
                for item in items:
                    self._add_shader_row(item, version, game_dir)
            self.app.dispatch_ui(render)
        except Exception as exc:
            self.app.dispatch_ui(lambda error=str(exc): self.addon_status.configure(text=f"Ошибка поиска: {error}")
                                 if generation == self._shader_search_generation else None)

    def _add_shader_row(self, item, version, game_dir):
        row = ctk.CTkFrame(self.shaders_list, fg_color=("#FFFFFF", "#182c3d"), corner_radius=8)
        row.pack(fill="x", pady=4, padx=5)
        ctk.CTkLabel(row, text=item.get("title", "Шейдер"), font=("Arial", 13, "bold")).pack(side="left", padx=10, pady=7)
        ctk.CTkLabel(row, text=item.get("description", "")[:65], text_color=("#58788F", "#afc5d5")).pack(side="left", padx=5)
        ctk.CTkButton(row, text="Установить", width=95, command=lambda pid=item["project_id"], v=version, d=game_dir: self._install_shader(pid, v, d)).pack(side="right", padx=8, pady=5)

    def _install_shader(self, project_id, version, game_dir):
        if self._launching or self._addon_busy:
            self.addon_status.configure(text="Закройте игру или дождитесь завершения установки дополнений.")
            return
        if self.active_game_dir() != game_dir or self.active_profile_meta()["minecraft_version"] != version:
            self.addon_status.configure(text="Сборка изменилась. Повторите поиск шейдеров.")
            return
        self._addon_busy = True
        def status(text):
            self.app.dispatch_ui(lambda: self.addon_status.configure(text=text))
        def worker():
            try:
                install_modrinth_shader(project_id, status, game_dir, version)
            except Exception as exc:
                status(f"Ошибка установки: {exc}")
            finally:
                self.app.dispatch_ui(lambda: setattr(self, "_addon_busy", False))
        threading.Thread(target=worker, daemon=True).start()

    def refresh_mods(self):
        self._clear_list(self.mods_list)
        query, loader = self.mod_query.get().strip(), self.mod_loader.get()
        self.mods_status.configure(text="Поиск модов…")
        self._mod_search_generation += 1
        generation = self._mod_search_generation
        profile = dict(self.active_profile_meta())
        game_dir = self.active_game_dir()
        threading.Thread(target=self._load_mods_thread,
                         args=(query, loader, profile, game_dir, generation), daemon=True).start()

    def _load_mods_thread(self, query, loader, profile, game_dir, generation):
        try:
            results = search_modrinth_mods(query, loader=loader, game_version=profile["minecraft_version"])
            def render():
                if generation != self._mod_search_generation:
                    return
                if self.active_game_dir() != game_dir:
                    self.mods_status.configure(text="Сборка изменилась. Повторите поиск модов.")
                    return
                self.mods_status.configure(text=f"Найдено проектов: {len(results)}")
                for item in results:
                    self._add_mod_row(item, loader, profile, game_dir)
            self.app.dispatch_ui(render)
        except Exception as exc:
            def render_error(error=str(exc)):
                if generation == self._mod_search_generation:
                    self.mods_status.configure(text=f"Ошибка поиска: {error}")
            self.app.dispatch_ui(render_error)

    def _add_mod_row(self, item, loader, profile, game_dir):
        row = ctk.CTkFrame(self.mods_list, fg_color=("#FFFFFF", "#182c3d"), corner_radius=8)
        row.pack(fill="x", pady=3, padx=4)
        details = ctk.CTkFrame(row, fg_color="transparent")
        details.pack(side="left", fill="x", expand=True, padx=8, pady=5)
        ctk.CTkLabel(details, text=item["title"], font=("Arial", 13, "bold"), anchor="w").pack(fill="x")
        ctk.CTkLabel(details, text=f"{item.get('description','')[:100]} · Загрузок: {item.get('downloads',0):,}", text_color=("#58788F", "#afc5d5"), anchor="w").pack(fill="x")
        ctk.CTkButton(row, text="Установить", width=95, command=lambda pid=item["project_id"], l=loader, p=profile, d=game_dir: self._install_mod(pid, l, p, d)).pack(side="right", padx=8, pady=6)

    def _install_mod(self, project_id, loader, profile, game_dir):
        if self._launching or self._addon_busy:
            self.mods_status.configure(text="Закройте игру или дождитесь завершения установки дополнений.")
            return
        if self.active_game_dir() != game_dir or self.active_profile_meta() != profile:
            self.mods_status.configure(text="Сборка изменилась. Повторите поиск модов.")
            return
        if loader != profile["loader"]:
            self.mods_status.configure(text="Выберите загрузчик активной сборки.")
            return
        self._addon_busy = True
        self.mods_status.configure(text="Загрузка и проверка SHA-512…")
        def worker():
            try:
                result = install_modrinth_mod(project_id, loader=loader, game_version=profile["minecraft_version"], game_dir=game_dir)
                message = f"Установлен: {result['filename']}"
            except Exception as exc:
                message = f"Ошибка установки: {exc}"
            def finish():
                self._addon_busy = False
                self.mods_status.configure(text=message)
            self.app.dispatch_ui(finish)
        threading.Thread(target=worker, daemon=True).start()

    def refresh_installed_mods(self):
        self._mod_search_generation += 1
        self._clear_list(self.mods_list)
        try:
            game_dir = self.active_game_dir()
            mods = list_installed_mods(game_dir)
            for item in mods:
                row = ctk.CTkFrame(self.mods_list, fg_color=("#FFFFFF", "#182c3d"))
                row.pack(fill="x", padx=4, pady=3)
                ctk.CTkLabel(row, text=f"{item['name']} · {item['size']//1024} КБ", anchor="w").pack(side="left", padx=8, pady=6)
                ctk.CTkButton(row, text="Удалить", width=80, fg_color="#C65B67", command=lambda n=item["name"], d=game_dir: self._remove_mod(n, d)).pack(side="right", padx=6, pady=4)
            self.mods_status.configure(text=f"Установлено модов: {len(mods)}")
        except Exception as exc:
            self.mods_status.configure(text=f"Не удалось прочитать папку модов: {exc}")

    def _remove_mod(self, filename, game_dir):
        if self._launching or self._addon_busy or self.active_game_dir() != game_dir:
            self.mods_status.configure(text="Закройте игру и обновите список модов активной сборки.")
            return
        if not messagebox.askyesno("Удаление мода", f"Удалить {filename}? Игра должна быть закрыта."):
            return
        try:
            remove_installed_mod(filename, game_dir)
            self.refresh_installed_mods()
        except Exception as exc:
            messagebox.showerror("Ошибка удаления", str(exc))

    def refresh_resourcepacks(self):
        self._clear_list(self.packs_list)
        packs = list_resourcepacks(self.active_game_dir())
        if not packs:
            ctk.CTkLabel(self.packs_list, text="Ресурспаки пока не установлены").pack(pady=12)
        for name in packs:
            ctk.CTkLabel(self.packs_list, text=name, image=icon("cube", 16), compound="left", anchor="w").pack(fill="x", padx=10, pady=5)

    def refresh_versions(self):
        self._clear_list(self.versions_list)
        versions = installed_minecraft_versions(self.active_game_dir())
        if not versions:
            ctk.CTkLabel(self.versions_list, text="Установленные версии не найдены").pack(pady=12)
        for item in versions:
            ctk.CTkLabel(self.versions_list, text=f"{item['id']}  ·  {item['type']}", anchor="w").pack(fill="x", padx=10, pady=5)

