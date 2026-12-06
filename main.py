"""SparkyLauncher desktop application entry point."""
from __future__ import annotations

import os
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox

import customtkinter as ctk
from PIL import Image

from config import (load_config, save_config, resource_path, APP_VERSION,
                    RELEASE_MANIFEST_URL, PUBLISHER_PUBLIC_KEY, TRUSTED_DOWNLOAD_HOSTS)
from tab_main import MainAndAddonsTabs
from tab_profile_settings import ProfileAndSettingsTabs

from launcher_motion import FRAME_COUNT, FRAME_MS, navigation_frame, system_allows_motion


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
        self._friends_service = None
        self._friends_panel = None
        self._auto_backup_running = False
        self._update_check_running = False
        self._update_install_running = False
        self._page_frames: dict[str, ctk.CTkFrame] = {}
        self._nav_buttons: dict[str, ctk.CTkButton] = {}
        self._active_tab = None
        self._tab_motion_job = None
        self._allow_motion = not self.config_data.get("reduce_motion", False) and system_allows_motion()

        ctk.set_appearance_mode("light")
        ctk.set_default_color_theme("blue")
        self.configure(fg_color=COLORS["window"])
        self.title(f"Sparky Launcher v. {APP_VERSION}")
        self.geometry(self.config_data.get("window_size", "1180x760"))
        self.minsize(1000, 680)
        self.resizable(True, True)

        icon_file = resource_path("icon.ico")
        if os.path.isfile(icon_file):
            try:
                self.iconbitmap(icon_file)
            except Exception:
                pass

        self.wallpaper = None
        if self._uses_window_wallpaper():
            from launcher_wallpaper import WindowWallpaper
            self.wallpaper = WindowWallpaper(self, resource_path, self.config_data.get("bg_path"))
            self.add_wallpaper_surface(self, "#EAF7FF", 0.14)
        self._build_shell()
        self._build_pages()
        self.show_tab("play")
        self.after(40, self._drain_ui_queue)
        if "--qa-friends" not in sys.argv:
            self.after(15000, self._check_scheduled_backups)
        if "--qa-friends" not in sys.argv:
            self.after(3500, lambda: self._check_launcher_updates(manual=False))
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _uses_window_wallpaper(self):
        return sys.platform == "win32"

    def add_wallpaper_surface(self, parent, tint="#EAF7FF", opacity=0.25, *, radius=0):
        if self.wallpaper is not None:
            return self.wallpaper.add(parent, tint, opacity, radius=radius)
        return None

    def _build_shell(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.sidebar = ctk.CTkFrame(self, width=184, corner_radius=0, fg_color=COLORS["sidebar"])
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)
        self.add_wallpaper_surface(self.sidebar, "#EAF7FF", 0.64)

        brand = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        brand.pack(fill="x", padx=18, pady=(24, 28))
        self.add_wallpaper_surface(brand, "#EAF7FF", 0.64)
        try:
            with Image.open(resource_path("sparky-sparkles.png")) as mark:
                self.brand_mark = ctk.CTkImage(light_image=mark.convert("RGBA"), size=(28, 28))
        except OSError:
            self.brand_mark = None
        ctk.CTkLabel(brand, text=" SPARKY" if self.brand_mark else "SPARKY",
                     image=self.brand_mark, compound="left", text_color=COLORS["text"],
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
            ("friends", "♧", "SparkyFriends"),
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
        self.add_wallpaper_surface(self.sidebar_footer, "#EAF7FF", 0.64)
        ctk.CTkLabel(self.sidebar_footer, text="SPARKY MONITORING", text_color=COLORS["blue"],
                     font=ctk.CTkFont(size=10, weight="bold")).pack(anchor="w")
        ctk.CTkLabel(self.sidebar_footer, text=f"v. {APP_VERSION}", text_color="#7895A8",
                     font=ctk.CTkFont(size=10)).pack(anchor="w", pady=(3, 0))
        ctk.CTkButton(
            self.sidebar_footer, text="Проверить обновления", height=30,
            fg_color="#69BFEA", hover_color="#329FD8", text_color="#17364D",
            command=lambda: self._check_launcher_updates(manual=True),
        ).pack(fill="x", pady=(8, 0))

        self.workspace = ctk.CTkFrame(self, fg_color=COLORS["window"], corner_radius=0)
        self.workspace.grid(row=0, column=1, sticky="nsew", padx=0, pady=0)
        self.workspace.grid_rowconfigure(1, weight=1)
        self.workspace.grid_columnconfigure(0, weight=1)
        self.add_wallpaper_surface(self.workspace)

        self.header = ctk.CTkFrame(self.workspace, fg_color="transparent", height=32)
        self.header.grid(row=0, column=0, sticky="ew", padx=20, pady=(4, 0))
        self.header.grid_columnconfigure(0, weight=1)
        self.add_wallpaper_surface(self.header, "#EAF7FF", 0.42, radius=14)
        self.page_title = ctk.CTkLabel(self.header, text="Добро пожаловать в Sparky Launcher", text_color="#24577D",
                                       font=ctk.CTkFont(size=20, weight="bold"))
        self.page_title.grid(row=0, column=0, sticky="sw")
        self.page_subtitle = ctk.CTkLabel(self.header, text="Твоя игровая библиотека в одном месте",
                                          text_color=COLORS["muted"], font=ctk.CTkFont(size=12))
        self.page_subtitle.grid(row=1, column=0, sticky="nw", pady=(2, 0))

        self.content = ctk.CTkFrame(self.workspace, fg_color="transparent")
        self.content.grid(row=1, column=0, sticky="nsew", padx=14, pady=(4, 8))
        self.add_wallpaper_surface(self.content)

    def _build_pages(self):
        # Existing feature modules are retained; only their host layout and visual shell change.
        self.tab_play = ctk.CTkFrame(self.content, fg_color=COLORS["panel"], corner_radius=18)
        self.add_wallpaper_surface(self.tab_play)
        self.tab_addons = self._new_page()
        self.tab_servers = self._new_page()
        self.tab_friends = self._new_page()
        ctk.CTkLabel(self.tab_friends,text="SparkyFriends · закрытый локальный тест",text_color=COLORS["text"]).pack(pady=24)
        ctk.CTkLabel(self.tab_friends,text="Тестовые данные удаляются при выходе. Общение через интернет отключено.",wraplength=550,text_color=COLORS["muted"]).pack(pady=8)
        ctk.CTkButton(self.tab_friends,text="Начать локальный тест",command=self._open_friends).pack(pady=8)
        self.tab_accounts = ctk.CTkScrollableFrame(self.content, fg_color=COLORS["panel"], corner_radius=18)
        self.tab_settings = ctk.CTkScrollableFrame(self.content, fg_color=COLORS["panel"], corner_radius=18)

        main_tabs = MainAndAddonsTabs(self)
        self.main_tabs = main_tabs
        main_tabs.build_play_tab(self.tab_play)
        main_tabs.build_launch_bar(self.workspace)
        main_tabs.build_addons_tab(self.tab_addons)
        main_tabs.build_servers_tab(self.tab_servers)
        profile_tabs = ProfileAndSettingsTabs(self, main_tabs.current_nick_label)
        self.profile_tabs = profile_tabs
        profile_tabs.build_accounts_tab(self.tab_accounts)
        profile_tabs.build_settings_tab(self.tab_settings)
        from backup_scheduler import normalize_schedule
        schedule = normalize_schedule(self.config_data.get("auto_world_backup"))
        self.config_data["auto_world_backup"] = schedule
        if schedule["enabled"] and hasattr(profile_tabs, "auto_backup_status"):
            profile_tabs.auto_backup_status.configure(
                text=f"Автокопирование включено · каждые {schedule['interval_hours']} ч · до 7 копий на мир",
                text_color="#25834A",
            )

        self._page_frames = {
            "play": self.tab_play,
            "addons": self.tab_addons,
            "servers": self.tab_servers,
            "friends": self.tab_friends,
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

    def _write_update_log(self, message):
        """Persist updater diagnostics so silent startup failures are actionable."""
        try:
            base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or os.path.expanduser("~")
            folder = os.path.join(base, "SparkyLauncher", "logs")
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, "update-check.log")
            with open(path, "a", encoding="utf-8") as stream:
                stream.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {message}\n")
            return path
        except Exception:
            return "не удалось создать журнал"

    def _check_launcher_updates(self, manual=False):
        """Check the publisher-signed release manifest without blocking the UI."""
        if self._closing:
            return
        if self._update_check_running:
            if manual:
                messagebox.showinfo(
                    "Проверка обновлений",
                    "Проверка уже выполняется. Подождите несколько секунд.",
                    parent=self,
                )
            return
        if not getattr(sys, "frozen", False):
            if manual:
                messagebox.showinfo(
                    "Обновление Sparky Launcher",
                    "Встроенное обновление доступно в установленной версии лаунчера.",
                    parent=self,
                )
            return
        self._update_check_running = True
        log_path = self._write_update_log(f"Проверка запущена; версия лаунчера: {APP_VERSION}")

        def worker():
            release = None
            error = None
            try:
                from update_manager import check_for_updates
                release = check_for_updates(
                    RELEASE_MANIFEST_URL, APP_VERSION,
                    PUBLISHER_PUBLIC_KEY, TRUSTED_DOWNLOAD_HOSTS,
                )
                if release:
                    self._write_update_log(f"Найдено обновление: {release.get('version')}")
                else:
                    self._write_update_log(f"Проверка успешна; обновлений новее {APP_VERSION} нет")
            except Exception as exc:
                error = f"{type(exc).__name__}: {exc}"
                self._write_update_log(f"ОШИБКА проверки: {error}")

            def finish():
                self._update_check_running = False
                if self._closing:
                    return
                if release:
                    version = release.get("version", "новая версия")
                    if messagebox.askyesno(
                        "Sparky Launcher — Обновление",
                        f"Доступно новое обновление Sparky Launcher v. {version}!\n\n"
                        "Для более комфортной и стабильной игры рекомендуем обновить "
                        "лаунчер до последней версии.\n\n"
                        "Обновим лаунчер сейчас?",
                        parent=self,
                    ):
                        self._install_launcher_update(release)
                elif error and manual:
                    messagebox.showerror(
                        "Не удалось проверить обновления",
                        f"Версия лаунчера: {APP_VERSION}\n\n"
                        f"Причина: {error[:500]}\n\n"
                        f"Журнал диагностики: {log_path}",
                        parent=self,
                    )
                elif manual and not error:
                    messagebox.showinfo(
                        "Sparky Launcher",
                        f"Проверка обновлений завершена. Установлена последняя версия — v. {APP_VERSION}.",
                        parent=self,
                    )
                # Automatic checks stay silent unless a newer signed release
                # is available. Errors remain in the update diagnostics log.

            self.dispatch_ui(finish)

        threading.Thread(
            target=worker, daemon=True, name="SparkyLauncherUpdateCheck",
        ).start()

    def _install_launcher_update(self, release):
        """Download a verified installer, confirm the PowerShell helper, then exit."""
        if self._update_install_running or self._closing:
            return
        self._update_install_running = True

        def worker():
            try:
                from self_updater import download_launcher_installer, hand_off_to_installer
                installer = download_launcher_installer(release, TRUSTED_DOWNLOAD_HOSTS)
                self._write_update_log(f"Установщик скачан и проверен: {installer}")
                helper_script = hand_off_to_installer(
                    installer, sys.executable, os.path.dirname(sys.executable),
                    process_id=os.getpid(),
                )
                self._write_update_log(f"PowerShell подтвердил выполнение помощника: {helper_script}")

                def finish():
                    self._closing = True
                    self.destroy()
                self.dispatch_ui(finish)
            except Exception as exc:
                message = f"{type(exc).__name__}: {exc}"
                self._write_update_log(f"ОШИБКА передачи управления: {message}")

                def show_error():
                    self._update_install_running = False
                    messagebox.showerror(
                        "Не удалось запустить обновление",
                        f"Лаунчер не будет закрыт, пока помощник обновления не подтвердит запуск.\n\n"
                        f"{message[:700]}\n\n"
                        "Журналы: %TEMP%\\SparkyLauncherUpdates\\update-handoff.log и "
                        "powershell-output.log",
                        parent=self,
                    )
                self.dispatch_ui(show_error)

        threading.Thread(
            target=worker, daemon=True, name="SparkyLauncherUpdateInstall",
        ).start()

    def _check_scheduled_backups(self):
        """Check opt-in backup schedule without blocking Tk's UI thread."""
        if self._closing:
            return
        try:
            from backup_scheduler import normalize_schedule, run_due_backups
            schedule = normalize_schedule(self.config_data.get("auto_world_backup"))
            if not schedule["enabled"] or self._auto_backup_running:
                return
            if schedule["next_run"] and time.time() < schedule["next_run"]:
                return
            if getattr(self.main_tabs, "_launching", False):
                if hasattr(self.profile_tabs, "auto_backup_status"):
                    self.profile_tabs.auto_backup_status.configure(
                        text="Резервная копия отложена до закрытия Minecraft",
                        text_color="#B07824",
                    )
                return
            game_dir = self.profile_tabs._active_backup_game_dir()
            self._auto_backup_running = True

            def worker():
                try:
                    result = run_due_backups(game_dir, schedule, game_running=False)
                except Exception as exc:
                    result = {
                        "status": "error",
                        "schedule": {
                            **schedule,
                            "next_run": time.time() + 3600,
                            "last_status": f"Ошибка автокопирования: {str(exc)[:300]}",
                        },
                        "backups": [],
                        "errors": [str(exc)],
                    }

                def finish():
                    self._auto_backup_running = False
                    self.config_data["auto_world_backup"] = result["schedule"]
                    save_config(self.config_data)
                    if hasattr(self.profile_tabs, "auto_backup_status"):
                        status = result["schedule"].get("last_status", "")
                        color = "#25834A" if result["status"] in {"completed", "empty"} else "#B07824"
                        self.profile_tabs.auto_backup_status.configure(
                            text=status or "Автоматические копии обновлены",
                            text_color=color,
                        )
                self.dispatch_ui(finish)

            threading.Thread(
                target=worker, daemon=True, name="SparkyScheduledWorldBackup",
            ).start()
        except Exception as exc:
            print(f"Scheduled backup check failed: {exc}")
        finally:
            if not self._closing:
                self.after(60000, self._check_scheduled_backups)

    def _open_friends(self):
        if self._friends_panel is not None:
            return
        existing=set(self.tab_friends.winfo_children())
        try:
            from social_api.local_service import LocalFriendsService
            from sparkyfriends_ui import FriendsPanel
            self._friends_service=LocalFriendsService()
            self._friends_panel=FriendsPanel(self.tab_friends,port=self._friends_service.port)
        except Exception:
            self._friends_panel=None
            for child in self.tab_friends.winfo_children():
                if child not in existing:
                    child.destroy()
            if self._friends_service is not None:
                self._friends_service.close()
                self._friends_service=None
            messagebox.showerror("SparkyFriends","Не удалось запустить локальный тест. Попробуйте ещё раз.",parent=self)
            return
        for child in self.tab_friends.winfo_children():
            if child is not self._friends_panel:
                child.destroy()
        self._friends_panel.pack(fill="both",expand=True)

    def destroy(self):
        service=getattr(self,"_friends_service",None)
        if service is not None:
            self._friends_service=None
            service.close()
        super().destroy()

    def _on_close(self):
        self._closing = True
        self._cancel_tab_motion()
        self.destroy()

    def _cancel_tab_motion(self):
        if self._tab_motion_job is not None:
            self.after_cancel(self._tab_motion_job)
            self._tab_motion_job = None

    def _animate_tab(self, name, frame, step=0):
        self._tab_motion_job = None
        if self._closing or name != self._active_tab:
            return
        offset, color = navigation_frame(step, end=COLORS["panel_alt"])
        if name != "play":
            # Keep the wallpaper itself still when returning to the home page.
            frame.pack(pady=(offset, 0))
        button = self._nav_buttons.get(name)
        if button is not None:
            button.configure(fg_color=color)
        if step < FRAME_COUNT:
            self._tab_motion_job = self.after(FRAME_MS, self._animate_tab, name, frame, step + 1)

    def show_tab(self, name):
        titles = {
            "play": ("Добро пожаловать в Sparky Launcher", ""),
            "addons": ("Моды и дополнения", "Персонализируй Minecraft под себя"),
            "servers": ("Каталог серверов", "Находи миры и подключайся к друзьям"),
            "friends": ("SparkyFriends", "Найди своих. Играй вместе. · Локальный тест"),
            "accounts": ("Игровые аккаунты", "Управляй локальными профилями игрока"),
            "settings": ("Настройки лаунчера", "Производительность, Java и диагностика"),
        }
        if name not in self._page_frames:
            return
        if name == self._active_tab:
            self.main_tabs.sync_launch_bar()
            return
        self._cancel_tab_motion()
        animate = self._active_tab is not None and self._allow_motion
        self._active_tab = name
        for frame in self._page_frames.values():
            frame.pack_forget()
        active_frame = self._page_frames[name]
        active_frame.pack(fill="both", expand=True, pady=(8, 0) if animate and name != "play" else 0)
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
        if subtitle:
            self.page_subtitle.grid()
        else:
            self.page_subtitle.grid_remove()
        self.main_tabs.sync_launch_bar()
        if animate:
            self._animate_tab(name, active_frame)

    def choose_background(self):
        path = filedialog.askopenfilename(filetypes=[("Images", "*.png *.jpg *.jpeg")])
        if path:
            self.config_data["bg_path"] = path
            save_config(self.config_data)
            self.apply_background(path)

    def apply_background(self, custom_path):
        if self.wallpaper is not None:
            self.wallpaper.reload(custom_path)
        if hasattr(self, "main_tabs") and hasattr(self.main_tabs, "refresh_background"):
            self.main_tabs.refresh_background()


if __name__ == "__main__":
    if "--qa-sparky-ui" in sys.argv:
        # Validate resources extracted from the actual installed executable.
        # All mutations are confined to an ephemeral QA instance.
        import tempfile
        import hashlib
        import json
        from pathlib import Path
        from sparky_ui_install import bundled_ui, disable_client_mod
        from sparky_ui_pack import set_pack_active
        from ice_pack import install_pack, PACK_NAME
        with tempfile.TemporaryDirectory(prefix="sparky-ui-embedded-qa-") as tmp:
            root = Path(tmp)
            bundle = Path(resource_path("sparky-ui-bundle"))
            manifest = json.loads((bundle/"manifest.json").read_text(encoding="utf-8"))
            mod = bundled_ui(root, "1.21.11", "fabric", bundle)
            assert hashlib.sha256(mod.read_bytes()).hexdigest() == manifest["mod_sha256"]
            assert hashlib.sha256((root/"mods"/"sparky-fabric-api-managed.jar").read_bytes()).hexdigest() == manifest["fabric_api_sha256"]
            install_pack(root, "1.21.11")
            set_pack_active(root, True)
            assert "file/"+PACK_NAME in (root/"options.txt").read_text(encoding="utf-8")
            disable_client_mod(root, manifest["mod_sha256"])
            set_pack_active(root, False)
            assert not mod.exists()
            assert "file/"+PACK_NAME not in (root/"options.txt").read_text(encoding="utf-8")
        raise SystemExit(0)
    app = SparkyLauncher()
    if "--qa-friends" in sys.argv:
        result={"ok":False}
        app.show_tab("friends")
        app._open_friends()
        panel=app._friends_panel
        if panel is None:
            app.destroy()
            raise SystemExit(1)
        credentials={"nick":"IntegratedQA","password":"synthetic-qa-password"}
        def profile_done(response):
            data=response["data"]
            result["ok"]=data["nick"]=="IntegratedQA" and not data["discoverable"]
            app.quit()
        def login_done(response):
            panel.token=response["token"]
            panel.request_async("/me",None,profile_done)
        def register_done(response):
            panel.request_async("/login",credentials,login_done)
        panel.request_async("/register",credentials,register_done)
        app.after(20000,app.quit)
        app.mainloop()
        app.destroy()
        raise SystemExit(0 if result["ok"] else 1)
    app.mainloop()
