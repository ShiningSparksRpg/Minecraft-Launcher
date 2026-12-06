import os
import shutil
import subprocess
import sys
import webbrowser
import threading
from tkinter import filedialog, messagebox, simpledialog
import customtkinter as ctk
from config import GAME_DIR, GAME_VERSION, MODLOADER, save_config, get_recommended_ram, validate_nickname
from features import repair_client_files, apply_graphics_preset, import_from_default_minecraft
from diagnostics import build_diagnostic_report
from java_runtime import inspect_java
from profile_manager import list_profiles, create_profile, clone_profile, delete_profile, export_profile, import_profile, update_profile_settings
from microsoft_auth import configured_client_id, microsoft_login, list_microsoft_accounts, remove_microsoft_account
from preflight import run_preflight
from mod_manager import audit_mods, install_mod
from recovery_manager import create_recovery_snapshot, quarantine_mod, recovery_report, restore_quarantined_mod
from modrinth_catalog import search_mods, install_catalog_mod, install_modrinth_modpack


class ProfileAndSettingsTabs:
    def __init__(self, app, nick_label_ref):
        self.app = app
        self.nick_label_ref = nick_label_ref  # Ссылка на надпись с ником на главном экране

    # --- ВКЛАДКА 3: АККАУНТЫ И СКИНЫ ---
    def build_accounts_tab(self, parent):
        ctk.CTkLabel(parent, text="Управление профилями и скином", font=("Arial", 20, "bold")).pack(pady=(20, 15))
        self.profile_combo = ctk.CTkComboBox(parent, values=self.app.config_data["profiles"], width=250, command=self.select_profile)
        self.profile_combo.set(self.app.config_data["active_nick"])
        self.profile_combo.pack(pady=10)

        add_frame = ctk.CTkFrame(parent, fg_color="transparent")
        add_frame.pack(pady=10)
        self.new_nick_entry = ctk.CTkEntry(add_frame, placeholder_text="Новый никнейм", width=180)
        self.new_nick_entry.pack(side="left", padx=5)
        ctk.CTkButton(add_frame, text="Добавить", width=80, command=self.add_profile).pack(side="left", padx=5)

        ctk.CTkButton(parent, text="Загрузить файл скина (.png)", width=250, fg_color="#2E8B57", command=self.upload_skin).pack(pady=(20, 5))
        self.skin_status = ctk.CTkLabel(parent, text="Скин привязывается к активному нику", font=("Arial", 12), text_color="gray")
        self.skin_status.pack()

        # Официальный Microsoft / Xbox / Minecraft Java account flow.
        ctk.CTkLabel(parent, text="Официальный аккаунт Minecraft Java", font=("Arial", 17, "bold")).pack(pady=(18, 5))
        self.microsoft_account_status = ctk.CTkLabel(parent, text="Microsoft-аккаунт не подключён", text_color="#58788F")
        self.microsoft_account_status.pack(pady=3)
        auth_actions = ctk.CTkFrame(parent, fg_color="transparent")
        auth_actions.pack(pady=5)
        ctk.CTkButton(auth_actions, text="Войти через Microsoft", width=190, command=self.microsoft_sign_in).pack(side="left", padx=4)
        ctk.CTkButton(auth_actions, text="Обновить список", width=130, command=self.refresh_microsoft_accounts).pack(side="left", padx=4)
        ctk.CTkButton(auth_actions, text="Удалить аккаунт", width=130, fg_color="#B94A48", command=self.remove_selected_microsoft_account).pack(side="left", padx=4)
        self.microsoft_accounts_combo = ctk.CTkComboBox(parent, values=[], width=300, state="readonly")
        self.microsoft_accounts_combo.pack(pady=4)
        self.microsoft_account_cards = ctk.CTkFrame(parent, fg_color="transparent")
        self.microsoft_account_cards.pack(fill="x", padx=22, pady=(4, 8))
        ctk.CTkLabel(parent, text="Войдите в свой аккаунт Minecraft через официальный сайт Microsoft. Пароль вводится только в браузере.", wraplength=720, justify="left", text_color="#58788F").pack(padx=24, pady=(0, 5))
        self.refresh_microsoft_accounts()
        ctk.CTkButton(parent, text="Сделать выбранный Microsoft-аккаунт активным", width=300,
                      command=self.activate_microsoft_account).pack(pady=(0, 6))

        # Отдельные игровые сборки (не затрагивают старую папку .minecraft).
        ctk.CTkLabel(parent, text="Отдельные игровые сборки", font=("Arial", 17, "bold")).pack(pady=(22, 6))
        self.game_profile_combo = ctk.CTkComboBox(parent, values=[], width=300, state="readonly")
        self.game_profile_combo.pack(pady=5)
        profile_actions = ctk.CTkFrame(parent, fg_color="transparent")
        profile_actions.pack(pady=5)
        ctk.CTkButton(profile_actions, text="＋ Создать", width=105, command=self.create_game_profile).pack(side="left", padx=4)
        ctk.CTkButton(profile_actions, text="Выбрать для игры", width=130, command=self.activate_game_profile).pack(side="left", padx=4)
        ctk.CTkButton(profile_actions, text="Экспорт", width=90, command=self.export_game_profile).pack(side="left", padx=4)
        ctk.CTkButton(profile_actions, text="Импорт", width=90, command=self.import_game_profile).pack(side="left", padx=4)
        ctk.CTkButton(profile_actions, text="Удалить", width=90, fg_color="#9B3434", command=self.delete_game_profile).pack(side="left", padx=4)
        ctk.CTkButton(profile_actions, text="Клонировать", width=105, command=self.clone_game_profile).pack(side="left", padx=4)
        self.game_profile_status = ctk.CTkLabel(parent, text="Сборки хранятся отдельно от основной игры", text_color="gray")
        self.game_profile_status.pack(pady=3)
        ctk.CTkButton(parent, text="⚙ Настройки выбранной сборки", width=260, command=self.edit_game_profile_settings).pack(pady=(4, 4))
        ctk.CTkButton(parent, text="Управление модами и совместимостью", width=300,
                      command=self.manage_mods).pack(pady=(4, 12))
        self.refresh_game_profiles()

    def _active_mod_context(self):
        profile_id = self.app.config_data.get("active_game_profile")
        profile = next((p for p in list_profiles() if p["id"] == profile_id), None)
        if profile:
            return profile["game_dir"], profile["loader"], profile["minecraft_version"]
        return GAME_DIR, MODLOADER, GAME_VERSION

    def _active_mod_target(self):
        game_dir, loader, _version = self._active_mod_context()
        return game_dir, loader

    def manage_mods(self):
        game_dir, loader = self._active_mod_target()
        window = ctk.CTkToplevel(self.app)
        window.title("Моды и совместимость · Sparky Launcher")
        window.geometry("720x560")
        window.transient(self.app)
        ctk.CTkLabel(window, text=f"Игровая сборка · {loader}", font=("Arial", 18, "bold")).pack(pady=(16, 5))
        ctk.CTkLabel(window, text="Установка выполняется из локального JAR. Перед изменениями сделайте резервную копию.",
                     text_color="#58788F", wraplength=650).pack(pady=(0, 10))
        status = ctk.CTkLabel(window, text="Загрузка списка модов…", text_color="#58788F")
        status.pack(pady=4)
        listing = ctk.CTkTextbox(window, width=660, height=300, wrap="word")
        listing.pack(padx=18, pady=8, fill="both", expand=True)
        selected = ctk.CTkComboBox(window, values=[], width=320, state="readonly")
        selected.pack(pady=6)
        quarantined = ctk.CTkComboBox(window, values=[], width=320, state="readonly")
        quarantined.pack(pady=4)

        def refresh():
            try:
                report = audit_mods(game_dir, loader)
                names = [item["file"] for item in report["mods"]]
                selected.configure(values=names or ["Нет установленных модов"])
                selected.set(names[0] if names else "Нет установленных модов")
                disabled_dir = os.path.join(game_dir, "disabled-mods")
                disabled_names = sorted(name for name in os.listdir(disabled_dir)
                                         if name.lower().endswith(".jar") and os.path.isfile(os.path.join(disabled_dir, name))) if os.path.isdir(disabled_dir) else []
                quarantined.configure(values=disabled_names or ["Карантин пуст"])
                quarantined.set(disabled_names[0] if disabled_names else "Карантин пуст")
                lines = [f"Найдено модов: {len(names)}", f"В карантине: {len(disabled_names)}", ""]
                lines.extend(f"• {item['file']} · {item.get('mod_id') or 'ID не определён'}" for item in report["mods"])
                if report["issues"]:
                    lines.extend(["", "ПРЕДУПРЕЖДЕНИЯ:"])
                    lines.extend(f"• {name}: {reason}" for name, reason in report["issues"])
                else:
                    lines.extend(["", "Проверка загрузчика и объявленных зависимостей не выявила проблем."])
                lines.extend(["", "Проверка версии Minecraft: для части JAR её нельзя достоверно определить по общим метаданным."])
                listing.configure(state="normal")
                listing.delete("1.0", "end")
                listing.insert("1.0", "\n".join(lines))
                listing.configure(state="disabled")
                status.configure(text="Проверка завершена" if report["status"] == "ok" else "Есть предупреждения — проверьте список",
                                 text_color="#25834A" if report["status"] == "ok" else "#B07824")
            except Exception as exc:
                status.configure(text=f"Ошибка проверки: {str(exc)[:180]}", text_color="#B94A48")

        def add_mod():
            source = filedialog.askopenfilename(parent=window, title="Выберите JAR-мод",
                                                filetypes=[("Minecraft mods", "*.jar")])
            if not source:
                return
            try:
                result = install_mod(source, game_dir, loader)
                messagebox.showinfo("Мод установлен", f"{result['file']} добавлен в выбранную сборку.", parent=window)
                refresh()
            except Exception as exc:
                messagebox.showerror("Не удалось установить мод", str(exc), parent=window)

        def delete_mod():
            filename = selected.get()
            if filename == "Нет установленных модов":
                return
            if not messagebox.askyesno("Отключить мод", f"Переместить {filename} в карантин? Файл сохранится и его можно будет вернуть.", parent=window):
                return
            try:
                quarantine_mod(game_dir, filename, confirmed=True)
                refresh()
            except Exception as exc:
                messagebox.showerror("Не удалось удалить мод", str(exc), parent=window)

        def restore_mod():
            filename = quarantined.get()
            if filename == "Карантин пуст":
                return
            if not messagebox.askyesno("Вернуть мод", f"Восстановить {filename} в папку mods?", parent=window):
                return
            try:
                restore_quarantined_mod(game_dir, filename, confirmed=True)
                refresh()
            except Exception as exc:
                messagebox.showerror("Не удалось восстановить мод", str(exc), parent=window)

        def analyze_crash():
            try:
                report = recovery_report(game_dir)
                lines = [f"Последний отчёт: {report['report'] or 'не найден'}", "", "РЕЗУЛЬТАТ АНАЛИЗА:"]
                lines.extend(f"• {item['category']}: {item['advice']}" for item in report["findings"])
                lines.extend(["", *report["actions"]])
                listing.configure(state="normal")
                listing.delete("1.0", "end")
                listing.insert("1.0", "\n".join(lines))
                listing.configure(state="disabled")
                status.configure(text="Анализ вылета завершён", text_color="#25834A")
            except Exception as exc:
                status.configure(text=f"Ошибка анализа: {str(exc)[:180]}", text_color="#B94A48")

        def snapshot():
            destination = filedialog.asksaveasfilename(parent=window, title="Сохранить резервную копию",
                                                       defaultextension=".zip",
                                                       filetypes=[("ZIP archive", "*.zip")])
            if not destination:
                return
            try:
                create_recovery_snapshot(game_dir, destination)
                messagebox.showinfo("Резервная копия", "Папки config и mods сохранены.", parent=window)
            except Exception as exc:
                messagebox.showerror("Ошибка резервной копии", str(exc), parent=window)

        def update_catalog_mods():
            if not messagebox.askyesno(
                "Обновление Modrinth",
                "Проверить обновления установленных через каталог модов? Перед заменой будет создана резервная копия config + mods. Изменённые вручную файлы автоматически обновляться не будут.",
                parent=window,
            ):
                return

            def worker():
                from datetime import datetime
                from pathlib import Path
                from modrinth_updates import check_modrinth_updates, update_modrinth_project
                report = check_modrinth_updates(game_dir)
                available = [item for item in report if item["status"] == "update_available"]
                protected = [item for item in report if item["status"] in {"modified", "missing"}]
                if not available:
                    return ("Обновлений нет.\n" if report else "Через каталог Sparky пока не установлено отслеживаемых модов.\n") + (
                        f"Файлов, требующих ручной проверки: {len(protected)}." if protected else "Все отслеживаемые файлы в порядке."
                    )
                backup_dir = Path(game_dir) / "backups"
                backup_dir.mkdir(parents=True, exist_ok=True)
                stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
                backup_path = backup_dir / f"mods-before-update-{stamp}.zip"
                suffix = 2
                while backup_path.exists():
                    backup_path = backup_dir / f"mods-before-update-{stamp}-{suffix}.zip"
                    suffix += 1
                create_recovery_snapshot(game_dir, backup_path)
                updated, failed = [], []
                for item in available:
                    try:
                        result = update_modrinth_project(game_dir, item["project_id"])
                        if result["updated"]:
                            updated.append(item["title"])
                    except Exception as exc:
                        failed.append(f"{item['title']}: {exc}")
                lines = [f"Обновлено модов: {len(updated)}", f"Резервная копия: {backup_path}"]
                if updated:
                    lines.extend(["", *[f"• {name}" for name in updated]])
                if failed:
                    lines.extend(["", "Не удалось обновить:", *[f"• {name}" for name in failed]])
                if protected:
                    lines.extend(["", f"Пропущено для защиты ручных изменений/отсутствующих файлов: {len(protected)}"])
                return "\n".join(lines)

            self._run_profile_download("Обновление Modrinth", worker)

        actions = ctk.CTkFrame(window, fg_color="transparent")
        actions.pack(pady=(4, 4))
        ctk.CTkButton(actions, text="Добавить JAR", command=add_mod).pack(side="left", padx=4)
        ctk.CTkButton(actions, text="Каталог Modrinth", command=self.open_modrinth_catalog).pack(side="left", padx=4)
        ctk.CTkButton(actions, text="Установить .mrpack", command=self.install_modpack_dialog).pack(side="left", padx=4)
        ctk.CTkButton(actions, text="Проверить", command=refresh).pack(side="left", padx=4)
        update_actions = ctk.CTkFrame(window, fg_color="transparent")
        update_actions.pack(pady=(0, 5))
        ctk.CTkButton(update_actions, text="↻ Обновить моды Modrinth", command=update_catalog_mods).pack(side="left", padx=4)
        recovery_actions = ctk.CTkFrame(window, fg_color="transparent")
        recovery_actions.pack(pady=(0, 5))
        ctk.CTkButton(recovery_actions, text="Анализ вылета", command=analyze_crash).pack(side="left", padx=4)
        ctk.CTkButton(recovery_actions, text="В карантин", fg_color="#B07824", command=delete_mod).pack(side="left", padx=4)
        ctk.CTkButton(recovery_actions, text="Вернуть", command=restore_mod).pack(side="left", padx=4)
        ctk.CTkButton(window, text="Создать резервную копию config + mods", command=snapshot).pack(pady=(0, 14))
        refresh()


    def _run_profile_download(self, title, worker):
        main_tabs = getattr(self.app, "main_tabs", None)
        if main_tabs and (getattr(main_tabs, "_launching", False) or getattr(main_tabs, "_addon_busy", False)):
            messagebox.showwarning(title, "Сначала закройте Minecraft и дождитесь завершения текущей операции.", parent=self.app)
            return
        if main_tabs:
            main_tabs._launching = True
            main_tabs.play_button.configure(state="disabled")

        def run():
            try:
                result = worker()
                self.app.dispatch_ui(lambda: messagebox.showinfo(title, result, parent=self.app))
            except Exception as exc:
                message = str(exc)
                self.app.dispatch_ui(lambda: messagebox.showerror(title, message, parent=self.app))
            finally:
                if main_tabs:
                    self.app.dispatch_ui(main_tabs._restore_launch_button)
        threading.Thread(target=run, daemon=True, name="SparkyModrinthInstall").start()

    def open_modrinth_catalog(self):
        game_dir, loader, minecraft_version = self._active_mod_context()
        if loader not in {"fabric", "forge", "neoforge", "quilt"}:
            messagebox.showwarning("Каталог модов", "Выберите сборку с Fabric, Forge, NeoForge или Quilt.", parent=self.app)
            return
        window = ctk.CTkToplevel(self.app)
        window.title("Каталог модов Modrinth · Sparky Launcher")
        window.geometry("760x620")
        window.minsize(680, 520)
        window.transient(self.app)
        ctk.CTkLabel(
            window, text=f"Совместимый каталог · Minecraft {minecraft_version} · {loader}",
            font=("Arial", 17, "bold"), text_color="#24577D",
        ).pack(pady=(16, 5))
        ctk.CTkLabel(
            window, text="Только проекты с совместимыми версиями. Загрузки проверяются по SHA-512/SHA-1.",
            text_color="#58788F",
        ).pack(pady=(0, 8))
        search_row = ctk.CTkFrame(window, fg_color="transparent")
        search_row.pack(fill="x", padx=20, pady=5)
        query = ctk.CTkEntry(search_row, placeholder_text="Например, Sodium, JEI или minimap")
        query.pack(side="left", fill="x", expand=True, padx=(0, 8))
        status = ctk.CTkLabel(window, text="Введите название мода для поиска.", text_color="#58788F")
        status.pack(pady=5)
        results_frame = ctk.CTkScrollableFrame(window, fg_color="#EAF7FF", corner_radius=12)
        results_frame.pack(fill="both", expand=True, padx=18, pady=8)
        empty = ctk.CTkLabel(results_frame, text="Совместимые моды появятся здесь.", text_color="#58788F")
        empty.pack(pady=28)

        def install_item(item):
            prompt = (
                f"Установить «{item['title']}» и его обязательные зависимости?\n\n"
                "Все JAR будут проверены по контрольным суммам. Существующие файлы не перезаписываются."
            )
            if not messagebox.askyesno("Установка мода", prompt, parent=window):
                return

            def worker():
                result = install_catalog_mod(item["project_id"], game_dir, minecraft_version, loader)
                tracking_note = ""
                try:
                    from modrinth_updates import record_modrinth_install
                    record_modrinth_install(
                        game_dir, item["project_id"], item["title"],
                        minecraft_version, loader, result["files"],
                    )
                    tracking_note = " Автообновления для основного мода включены."
                except Exception as exc:
                    tracking_note = f" Установка успешна, но отслеживание обновлений не включено: {exc}"
                return f"Установлено файлов: {result['installed_files']} (включая обязательные зависимости).{tracking_note}"

            self._run_profile_download("Modrinth", worker)

        def search():
            text = query.get().strip()
            if not text:
                status.configure(text="Введите название мода.", text_color="#B07824")
                return
            status.configure(text="Ищем совместимые версии в Modrinth…", text_color="#329FD8")
            for child in results_frame.winfo_children():
                child.destroy()

            def worker():
                try:
                    items = search_mods(text, minecraft_version, loader)

                    def show():
                        for child in results_frame.winfo_children():
                            child.destroy()
                        if not items:
                            ctk.CTkLabel(
                                results_frame, text="Подходящих модов не найдено.",
                                text_color="#58788F",
                            ).pack(pady=28)
                        for item in items:
                            card = ctk.CTkFrame(results_frame, fg_color="#FFFFFF", corner_radius=10)
                            card.pack(fill="x", padx=8, pady=6)
                            header = ctk.CTkFrame(card, fg_color="transparent")
                            header.pack(fill="x", padx=12, pady=(10, 2))
                            ctk.CTkLabel(
                                header, text=item["title"], font=("Arial", 15, "bold"),
                                text_color="#17364D", anchor="w",
                            ).pack(side="left", fill="x", expand=True)
                            ctk.CTkLabel(
                                header, text=f"{item['downloads']:,} загрузок",
                                text_color="#329FD8",
                            ).pack(side="right", padx=(8, 0))
                            ctk.CTkLabel(
                                card, text=item["description"], text_color="#58788F",
                                justify="left", anchor="w", wraplength=590,
                            ).pack(fill="x", padx=12, pady=(2, 6))
                            ctk.CTkButton(
                                card, text="Установить", width=120, height=32,
                                command=lambda selected=item: install_item(selected),
                            ).pack(anchor="e", padx=12, pady=(0, 10))
                        status.configure(
                            text=f"Найдено совместимых модов: {len(items)}",
                            text_color="#25834A",
                        )

                    self.app.dispatch_ui(show)
                except Exception as exc:
                    self.app.dispatch_ui(
                        lambda msg=str(exc): status.configure(text=msg[:200], text_color="#B94A48")
                    )

            threading.Thread(target=worker, daemon=True, name="SparkyModrinthSearch").start()

        ctk.CTkButton(search_row, text="Найти", width=100, command=search).pack(side="right")
        query.bind("<Return>", lambda _event: search())

    def install_modpack_dialog(self):
        game_dir, loader, minecraft_version = self._active_mod_context()
        if loader not in {"fabric", "forge", "neoforge", "quilt"}:
            messagebox.showwarning("Модпак", "Выберите сборку с поддерживаемым модлоадером.", parent=self.app)
            return
        source = filedialog.askopenfilename(parent=self.app, title="Выберите Modrinth-модпак",
                                            filetypes=[("Modrinth modpack", "*.mrpack")])
        if not source:
            return
        prompt = ("Установить модпак в выбранную сборку?\nMinecraft: {}\nЗагрузчик: {}\n\n"
                  "Все файлы будут проверены по контрольным суммам. Существующие файлы не перезаписываются.").format(
                      minecraft_version, loader)
        if not messagebox.askyesno("Установка модпака", prompt, parent=self.app):
            return
        def worker():
            result = install_modrinth_modpack(source, game_dir, minecraft_version, loader)
            return "Модпак установлен. Файлов: {}.".format(result["installed_files"])
        self._run_profile_download("Установка Modrinth-модпака", worker)

    def refresh_microsoft_accounts(self):
        accounts = list_microsoft_accounts()
        names = [a.get("username", "") for a in accounts if a.get("username")]
        self._microsoft_accounts = names
        self._microsoft_account_data = {a.get("username"): a for a in accounts if a.get("username")}
        self.microsoft_accounts_combo.configure(values=names or ["Нет подключённых аккаунтов"])
        if names:
            active = self.app.config_data.get("active_nick")
            self.microsoft_accounts_combo.set(active if active in names else names[0])
            self.microsoft_account_status.configure(text=f"Подключено аккаунтов Microsoft: {len(names)}", text_color="#25834A")
        else:
            self.microsoft_accounts_combo.set("Нет подключённых аккаунтов")
            self.microsoft_account_status.configure(text="Microsoft-аккаунт не подключён", text_color="#58788F")
        self._render_microsoft_account_cards(accounts)

    def _render_microsoft_account_cards(self, accounts):
        for child in self.microsoft_account_cards.winfo_children():
            child.destroy()
        if not accounts:
            ctk.CTkLabel(self.microsoft_account_cards, text="Подключённые аккаунты появятся здесь",
                         text_color="#58788F").pack(anchor="w", pady=4)
            return
        for account in accounts:
            name = account.get("username", "Игрок")
            uuid = account.get("uuid", "")
            active = name == self.app.config_data.get("active_nick")
            card = ctk.CTkFrame(self.microsoft_account_cards, fg_color="#EAF7FF" if active else "#F5FAFD",
                                corner_radius=10, border_width=1, border_color="#A9DDF5" if active else "#DCEEF8")
            card.pack(fill="x", pady=3)
            details = ctk.CTkFrame(card, fg_color="transparent")
            details.pack(side="left", fill="x", expand=True, padx=12, pady=8)
            ctk.CTkLabel(details, text=("●  " if active else "○  ") + name,
                         text_color="#17364D", font=("Arial", 13, "bold")).pack(anchor="w")
            ctk.CTkLabel(details, text=f"UUID: {uuid[:8]}…{uuid[-4:]}" if len(uuid) > 12 else f"UUID: {uuid or 'не указан'}",
                         text_color="#58788F", font=("Arial", 10)).pack(anchor="w")
            ctk.CTkButton(card, text="Активировать", width=105, height=30,
                          state="disabled" if active else "normal",
                          command=lambda n=name: self._activate_account_by_name(n)).pack(side="right", padx=10, pady=8)

    def _activate_account_by_name(self, username):
        if username not in getattr(self, "_microsoft_accounts", []):
            return
        self.app.config_data["active_nick"] = username
        if username not in self.app.config_data["profiles"]:
            self.app.config_data["profiles"].append(username)
        save_config(self.app.config_data)
        self.profile_combo.configure(values=self.app.config_data["profiles"])
        self.profile_combo.set(username)
        self.microsoft_accounts_combo.set(username)
        if self.nick_label_ref:
            self.nick_label_ref.configure(text=f"Игрок: {username}")
        self.refresh_microsoft_accounts()

    def activate_microsoft_account(self):
        self._activate_account_by_name(self.microsoft_accounts_combo.get())

    def microsoft_sign_in(self):
        try:
            client_id = configured_client_id()
        except ValueError as exc:
            self.microsoft_account_status.configure(text=str(exc), text_color="#B94A48")
            return
        self.microsoft_account_status.configure(text="Откроется официальный вход Microsoft в браузере…", text_color="#329FD8")
        def worker():
            try:
                result = microsoft_login(client_id)
                def success():
                    nick = result["username"]
                    if nick not in self.app.config_data["profiles"]:
                        self.app.config_data["profiles"].append(nick)
                    self.app.config_data["active_nick"] = nick
                    self.profile_combo.configure(values=self.app.config_data["profiles"])
                    self.profile_combo.set(nick)
                    save_config(self.app.config_data)
                    if self.nick_label_ref:
                        self.nick_label_ref.configure(text=f"Игрок: {nick}")
                    self.refresh_microsoft_accounts()
                    self.microsoft_account_status.configure(text=f"Minecraft Java подтверждён: {nick}", text_color="#25834A")
                    messagebox.showinfo("Microsoft", f"Аккаунт Minecraft Java подключён: {nick}", parent=self.app)
                self.app.dispatch_ui(success)
            except Exception as exc:
                self.app.dispatch_ui(lambda error=str(exc): self.microsoft_account_status.configure(text=f"Ошибка входа: {error[:180]}", text_color="#B94A48"))
        threading.Thread(target=worker, daemon=True, name="SparkyMicrosoftOAuth").start()

    def remove_selected_microsoft_account(self):
        username = self.microsoft_accounts_combo.get()
        if username not in getattr(self, "_microsoft_accounts", []):
            return
        if not messagebox.askyesno("Удаление аккаунта", f"Удалить сохранённую сессию {username} из этого лаунчера?", parent=self.app):
            return
        try:
            remove_microsoft_account(username)
            self.refresh_microsoft_accounts()
            messagebox.showinfo("Аккаунт", "Сохранённые токены и данные аккаунта удалены.", parent=self.app)
        except Exception as exc:
            messagebox.showerror("Ошибка", str(exc), parent=self.app)

    def select_profile(self, choice):
        self.app.config_data["active_nick"] = choice
        save_config(self.app.config_data)
        if self.nick_label_ref:
            self.nick_label_ref.configure(text=f"Игрок: {choice}")

    def add_profile(self):
        nick = self.new_nick_entry.get().strip()
        if not validate_nickname(nick):
            messagebox.showwarning("Некорректный ник", "Используйте 3–16 символов: латинские буквы, цифры и _.")
            return
        if nick not in self.app.config_data["profiles"]:
            self.app.config_data["profiles"].append(nick)
            self.profile_combo.configure(values=self.app.config_data["profiles"])
            self.profile_combo.set(nick)
            self.select_profile(nick)
            self.new_nick_entry.delete(0, "end")

    def refresh_game_profiles(self):
        profiles = list_profiles()
        self._game_profiles = profiles
        labels = [f"{p['name']} · {p['minecraft_version']} · {p['loader']}" for p in profiles]
        self._game_profile_labels = {label: p["id"] for label, p in zip(labels, profiles)}
        self.game_profile_combo.configure(values=labels or ["Нет игровых сборок"])
        active_id = self.app.config_data.get("active_game_profile")
        active_label = next((label for label, pid in self._game_profile_labels.items() if pid == active_id), None)
        self.game_profile_combo.set(active_label or (labels[0] if labels else "Нет игровых сборок"))
        if active_label is None and active_id:
            self.app.config_data.pop("active_game_profile", None)
            save_config(self.app.config_data)

    def edit_game_profile_settings(self):
        profile_id = self._game_profile_labels.get(self.game_profile_combo.get())
        profile = next((p for p in self._game_profiles if p["id"] == profile_id), None)
        if not profile:
            messagebox.showwarning("Сборка", "Сначала выберите игровую сборку.", parent=self.app)
            return
        ram_text = simpledialog.askstring("Настройки сборки", f"ОЗУ для «{profile['name']}» в ГБ (2–16):",
                                          initialvalue=str(profile.get("ram_gb", 4)), parent=self.app)
        if ram_text is None:
            return
        java_path = simpledialog.askstring("Java для сборки",
            "Полный путь к java.exe. Оставьте поле пустым для автоматического выбора:",
            initialvalue=profile.get("java_path", ""), parent=self.app)
        if java_path is None:
            return
        try:
            updated = update_profile_settings(profile_id, ram_gb=int(ram_text), java_path=java_path)
            self.refresh_game_profiles()
            self.game_profile_status.configure(
                text=f"Сохранено: {updated['ram_gb']} ГБ ОЗУ · {'своя Java' if updated['java_path'] else 'авто-Java'}",
                text_color="#25834A")
        except Exception as exc:
            messagebox.showerror("Настройки сборки", str(exc), parent=self.app)

    def activate_game_profile(self):
        profile_id = self._game_profile_labels.get(self.game_profile_combo.get())
        if not profile_id:
            messagebox.showwarning("Сборка не выбрана", "Сначала создайте или импортируйте игровую сборку.")
            return
        self.app.config_data["active_game_profile"] = profile_id
        save_config(self.app.config_data)
        profile = next((p for p in self._game_profiles if p["id"] == profile_id), None)
        if profile:
            self.game_profile_status.configure(text=f"Активная сборка: {profile['name']} · {profile['minecraft_version']} · {profile['loader']}", text_color="#2ECC71")

    def create_game_profile(self):
        name = simpledialog.askstring("Новая сборка", "Название сборки:", parent=self.app)
        if not name:
            return
        version = simpledialog.askstring("Версия Minecraft", "Версия (например, 1.21.11):", initialvalue="1.21.11", parent=self.app)
        if not version:
            return
        loader = simpledialog.askstring("Загрузчик", "vanilla / fabric / forge / neoforge / quilt:", initialvalue="vanilla", parent=self.app)
        if not loader:
            return
        try:
            item = create_profile(name, version.strip(), loader.strip().lower(), self.app.config_data.get("ram_gb", 4))
            self.refresh_game_profiles()
            self.game_profile_status.configure(text=f"Создана сборка: {item['name']}. Нажмите «Выбрать для игры».")
        except Exception as exc:
            messagebox.showerror("Не удалось создать сборку", str(exc))

    def clone_game_profile(self):
        profile_id = self._game_profile_labels.get(self.game_profile_combo.get())
        if not profile_id:
            messagebox.showwarning("Клонирование сборки", "Сначала выберите исходную сборку.", parent=self.app)
            return
        source = next((p for p in self._game_profiles if p["id"] == profile_id), None)
        if not source:
            return
        name = simpledialog.askstring(
            "Клонирование сборки",
            f"Новое название для копии «{source['name']}»:",
            initialvalue=f"{source['name']} Copy",
            parent=self.app,
        )
        if not name:
            return

        def worker():
            clone = clone_profile(profile_id, name)
            def refresh_selection():
                self.refresh_game_profiles()
                label = next(
                    (label for label, item_id in self._game_profile_labels.items() if item_id == clone["id"]),
                    clone["name"],
                )
                self.game_profile_combo.set(label)
                self.game_profile_status.configure(
                    text=f"Создана независимая копия «{clone['name']}». Исходная сборка не изменена.",
                    text_color="#25834A",
                )
            self.app.dispatch_ui(refresh_selection)
            return f"Сборка «{clone['name']}» скопирована. Моды, настройки и миры независимы от оригинала."

        self._run_profile_download("Клонирование сборки", worker)

    def export_game_profile(self):
        profile_id = self._game_profile_labels.get(self.game_profile_combo.get())
        if not profile_id:
            return
        path = filedialog.asksaveasfilename(defaultextension=".zip", initialfile=f"{profile_id}.zip", filetypes=[("ZIP", "*.zip")])
        if path:
            try:
                export_profile(profile_id, path)
                messagebox.showinfo("Экспорт", "Архив сборки сохранён.")
            except Exception as exc:
                messagebox.showerror("Ошибка экспорта", str(exc))

    def import_game_profile(self):
        path = filedialog.askopenfilename(filetypes=[("SPARKY profile", "*.zip")])
        if path:
            try:
                item = import_profile(path)
                self.refresh_game_profiles()
                self.game_profile_status.configure(text=f"Импортирована сборка: {item['name']}")
            except Exception as exc:
                messagebox.showerror("Ошибка импорта", str(exc))

    def delete_game_profile(self):
        profile_id = self._game_profile_labels.get(self.game_profile_combo.get())
        if not profile_id:
            return
        if messagebox.askyesno("Удаление сборки", "Удалить эту отдельную сборку вместе с её файлами? Это действие необратимо."):
            try:
                delete_profile(profile_id)
                if self.app.config_data.get("active_game_profile") == profile_id:
                    self.app.config_data.pop("active_game_profile", None)
                    save_config(self.app.config_data)
                self.refresh_game_profiles()
                self.game_profile_status.configure(text="Сборка удалена")
            except Exception as exc:
                messagebox.showerror("Ошибка удаления", str(exc))

    def upload_skin(self):
        file_path = filedialog.askopenfilename(filetypes=[("PNG Images", "*.png")])
        if file_path:
            try:
                from PIL import Image
                with Image.open(file_path) as image:
                    if image.format != "PNG" or image.size not in {(64, 64), (64, 32), (128, 128), (128, 64)}:
                        raise ValueError("Ожидается PNG-скин размером 64×64 или 64×32 (либо 2x).")
                    image.verify()
            except Exception as exc:
                messagebox.showerror("Некорректный скин", str(exc))
                return
            skins_dir = os.path.join(GAME_DIR, "CustomSkinLoader", "LocalSkin", "skins")
            os.makedirs(skins_dir, exist_ok=True)
            nick = self.app.config_data["active_nick"]
            shutil.copy(file_path, os.path.join(skins_dir, f"{nick}.png"))
            self.skin_status.configure(text=f"Скин для {nick} установлен!", text_color="#2ECC71")

    # --- ВКЛАДКА 4: НАСТРОЙКИ, ОПТИМИЗАЦИЯ И ПОЧИНКА ---
    def build_settings_tab(self, parent):
        ctk.CTkLabel(parent, text="Настройки, оптимизация и диагностика", font=("Arial", 18, "bold")).pack(pady=(12, 10))

        ram_frame = ctk.CTkFrame(parent, fg_color="#FFFFFF", corner_radius=10)
        ram_frame.pack(fill="x", padx=30, pady=5)
        ram = self.app.config_data.get("ram_gb", 4)
        self.ram_label = ctk.CTkLabel(ram_frame, text=f"Оперативная память (ОЗУ): {ram} ГБ")
        self.ram_label.pack(pady=(6, 0))

        self.ram_slider = ctk.CTkSlider(ram_frame, from_=2, to=16, number_of_steps=14, width=280, command=self.change_ram)
        self.ram_slider.set(ram)
        self.ram_slider.pack(pady=4)

        self.auto_ram_var = ctk.BooleanVar(value=self.app.config_data.get("auto_ram", True))
        ctk.CTkCheckBox(ram_frame, text="Авто-подбор ОЗУ под мой ПК", variable=self.auto_ram_var, command=self.toggle_auto_ram).pack(pady=(2, 8))

        preset_frame = ctk.CTkFrame(parent, fg_color="transparent")
        preset_frame.pack(pady=8)
        ctk.CTkLabel(preset_frame, text="Пресеты графики:").pack(side="left", padx=8)
        ctk.CTkButton(preset_frame, text="🚀 Максимум FPS", width=135, fg_color="#2E8B57", command=lambda: self.set_preset("fps")).pack(side="left", padx=5)
        ctk.CTkButton(preset_frame, text="✨ Красивая графика", width=145, command=lambda: self.set_preset("fancy")).pack(side="left", padx=5)
        ctk.CTkButton(preset_frame, text="🤖 Подобрать для моего ПК", width=175, command=self.apply_recommended_graphics).pack(side="left", padx=5)

        tools_frame = ctk.CTkFrame(parent, fg_color="transparent")
        tools_frame.pack(pady=10)
        ctk.CTkButton(tools_frame, text="📥 Импорт из .minecraft", width=170, command=self.do_import).pack(side="left", padx=5)
        ctk.CTkButton(tools_frame, text="🖼 Сменить фон", width=140, command=self.app.choose_background).pack(side="left", padx=5)
        ctk.CTkButton(tools_frame, text="Sparky Repair", width=160, fg_color="#C0392B", hover_color="#962D22", command=self.do_repair).pack(side="left", padx=5)

        utility_frame = ctk.CTkFrame(parent, fg_color="transparent")
        utility_frame.pack(pady=(2, 6))
        ctk.CTkButton(utility_frame, text="☕ Проверить Java", width=130, command=self.check_java).pack(side="left", padx=4)
        ctk.CTkButton(utility_frame, text="📁 Папка игры", width=120, command=lambda: self.open_folder(GAME_DIR)).pack(side="left", padx=4)
        ctk.CTkButton(utility_frame, text="📄 Папка логов", width=120, command=lambda: self.open_folder(os.path.join(GAME_DIR, "logs"))).pack(side="left", padx=4)

        ctk.CTkButton(parent, text="🧪 Проверить готовность ПК", width=240, command=self.run_system_check).pack(pady=(5, 5))
        ctk.CTkButton(parent, text="⚡ Sparky Boost · Рекомендации", width=260, command=self.show_sparky_boost).pack(pady=5)
        ctk.CTkButton(parent, text="📊 Диагностика FPS и узких мест", width=260, command=self.run_fps_diagnostics).pack(pady=5)
        ctk.CTkButton(parent, text="Проверить моды", width=240, command=self.check_mods).pack(pady=5)
        ctk.CTkButton(parent, text="Sparky Repair · Проверить файлы", width=240, command=self.audit_game_files).pack(pady=5)
        ctk.CTkButton(parent, text="Анализировать последний вылет", width=240, command=self.analyze_last_crash).pack(pady=5)
        ctk.CTkButton(parent, text="📋 Сохранить отчёт диагностики", width=240, command=self.export_diagnostics).pack(pady=(5, 10))
        ctk.CTkButton(parent, text="📦 Создать пакет для поддержки", width=240, command=self.export_support_bundle).pack(pady=(0, 10))

        ctk.CTkButton(parent, text="Sparky Visual · Установить / обновить", width=290, command=self.install_ice_pack).pack(pady=5)
        ctk.CTkButton(parent, text="Sparky Visual · Предпросмотр GUI", width=290, command=self.preview_ice_pack).pack(pady=5)
        ctk.CTkButton(parent, text="Sparky Visual · Отключить оформление", width=290, command=self.disable_ice_pack).pack(pady=5)
        ctk.CTkButton(parent, text="Sparky UI · Включить для сборки", width=290, command=self.enable_sparky_ui).pack(pady=5)
        ctk.CTkButton(parent, text="Sparky UI · Отключить для сборки", width=290, command=self.disable_sparky_ui).pack(pady=5)
        ctk.CTkButton(parent, text="SparkyFriends · Друзья и общение (тест)", width=290, command=self.open_sparkyfriends).pack(pady=5)

        ctk.CTkButton(parent, text="Проверить обновление лаунчера", command=lambda: self.release_task(False)).pack(pady=5)
        ctk.CTkButton(parent, text="Синхронизировать серверные моды", command=lambda: self.release_task(True)).pack(pady=5)

        backup_frame = ctk.CTkFrame(parent, fg_color="#FFFFFF", corner_radius=10)
        backup_frame.pack(fill="x", padx=24, pady=(12, 8))
        ctk.CTkLabel(
            backup_frame, text="Миры Minecraft · Резервные копии",
            font=("Arial", 15, "bold"), text_color="#24577D",
        ).pack(pady=(10, 3))
        ctk.CTkLabel(
            backup_frame,
            text="Создавайте ZIP-копии миров и восстанавливайте их без перезаписи существующих миров.",
            text_color="#58788F", wraplength=520,
        ).pack(padx=12, pady=(0, 7))
        backup_actions = ctk.CTkFrame(backup_frame, fg_color="transparent")
        backup_actions.pack(pady=(0, 10))
        ctk.CTkButton(
            backup_actions, text="📦 Создать резервную копию",
            command=self.create_world_backup_dialog,
        ).pack(side="left", padx=5)
        ctk.CTkButton(
            backup_actions, text="↩ Восстановить из ZIP",
            command=self.restore_world_backup_dialog,
        ).pack(side="left", padx=5)
        ctk.CTkButton(
            backup_actions, text="Посмотреть копии",
            command=self.show_world_backups_dialog,
        ).pack(side="left", padx=5)
        self.auto_backup_status = ctk.CTkLabel(
            backup_frame, text="Автокопирование выключено", text_color="#58788F",
        )
        self.auto_backup_status.pack(pady=(0, 5))
        ctk.CTkButton(
            backup_frame, text="⏱ Настроить автокопирование (пока лаунчер открыт)",
            command=self.configure_auto_backup_dialog,
        ).pack(pady=(0, 10))


    def open_sparkyfriends(self):
        self.app.show_tab("friends")

    def show_sparky_boost(self):
        import psutil
        from sparky_tools import extended_boost_plan, format_boost_report
        def collect_report():
            memory = psutil.virtual_memory()
            available = memory.available // (1024**2)
            total = memory.total // (1024**2)
            cpus = psutil.cpu_count(logical=True) or 1
            return format_boost_report(available, total, cpus, extended_boost_plan(available, total, cpus))
        try:
            report = collect_report()
        except (OSError, ValueError, psutil.Error):
            messagebox.showwarning("Sparky Boost", "Не удалось получить сведения о компьютере. Повторите диагностику.", parent=self.app)
            return
        window = ctk.CTkToplevel(self.app)
        window.title("Sparky Boost · рекомендации")
        window.geometry("560x470")
        window.transient(self.app)
        ctk.CTkLabel(window, text="⚡ Sparky Boost", font=("Arial", 22, "bold"),
                     text_color="#24577D").pack(pady=(18, 5))
        ctk.CTkLabel(window, text="Подбор рекомендаций по текущему состоянию ПК",
                     text_color="#58788F").pack(pady=(0, 10))
        details = ctk.CTkTextbox(window, width=500, height=285, wrap="word")
        details.pack(fill="both", expand=True, padx=18, pady=8)
        details.insert("1.0", report)
        details.configure(state="disabled")
        actions = ctk.CTkFrame(window, fg_color="transparent")
        actions.pack(pady=12)
        def refresh_report():
            nonlocal report
            try:
                report = collect_report()
            except (OSError, ValueError, psutil.Error):
                messagebox.showwarning("Sparky Boost", "Не удалось обновить сведения о компьютере.", parent=window)
                return
            details.configure(state="normal")
            details.delete("1.0", "end")
            details.insert("1.0", report)
            details.configure(state="disabled")
        def copy_report():
            window.clipboard_clear()
            window.clipboard_append(report)
            messagebox.showinfo("Sparky Boost", "Рекомендации скопированы.", parent=window)
        ctk.CTkButton(actions, text="Обновить", width=90,
                      command=refresh_report).pack(side="left", padx=5)
        ctk.CTkButton(actions, text="Копировать рекомендации",
                      command=copy_report).pack(side="left", padx=5)
        ctk.CTkButton(actions, text="Закрыть", fg_color="#58788F",
                      command=window.destroy).pack(side="left", padx=5)

    def preview_ice_pack(self):
        from io import BytesIO
        from PIL import Image
        from ice_pack import preview_entries, GAME_VERSION
        try:
            directory, _, version = self._active_mod_context()
            entries = preview_entries(directory if version == GAME_VERSION else None)
            window = ctk.CTkToplevel(self.app)
            window.title("Sparky Visual — предпросмотр")
            window.geometry("760x650")
            ctk.CTkLabel(window, text=f"Логотип, загрузка, меню, панорама, GUI и HUD · {len(entries)} текстур · без изменения файлов игры", wraplength=700).pack(pady=8)
            if version != GAME_VERSION:
                ctk.CTkLabel(window, text=f"Демонстрация для Minecraft {GAME_VERSION}. Выбранная версия: {version}", text_color="#58788F", wraplength=700).pack(pady=(0, 6))
            grid = ctk.CTkScrollableFrame(window)
            grid.pack(fill="both", expand=True, padx=10, pady=10)
            window._preview_images = []
            for index, (path, data) in enumerate(sorted(entries.items())):
                with Image.open(BytesIO(data)) as source:
                    image = source.convert("RGBA")
                image.thumbnail((220, 220), Image.Resampling.NEAREST)
                tile = ctk.CTkFrame(grid)
                tile.grid(row=index//3, column=index%3, padx=5, pady=5, sticky="n")
                preview = ctk.CTkImage(light_image=image, dark_image=image, size=image.size)
                window._preview_images.append(preview)
                ctk.CTkLabel(tile, text="", image=preview).pack(padx=4, pady=4)
                name = path.rsplit("/", 1)[-1]
                category = path.rsplit("/", 2)[-2] if "/" in path else "pack"
                ctk.CTkLabel(tile, text=name, wraplength=210).pack(pady=(4, 0))
                ctk.CTkLabel(tile, text=category, text_color="#58788F").pack(pady=(0, 4))
        except Exception as exc:
            messagebox.showerror("Sparky Visual", str(exc), parent=self.app)

    def install_ice_pack(self):
        from ice_pack import install_pack_verified
        game_dir, _loader, version = self._active_mod_context()
        if not messagebox.askyesno(
            "Sparky Visual",
            "Установить или обновить Sparky Visual в выбранной сборке?\n"
            "Оформление включится автоматически при следующем запуске Minecraft. "
            "Оригинальные файлы игры не изменяются.",
            parent=self.app,
        ):
            return
        try:
            self._ensure_game_stopped_for_backup()
            from pathlib import Path
            import hashlib
            from ice_pack import PACK_NAME, read_existing_pack
            target = Path(game_dir).resolve() / "resourcepacks" / PACK_NAME
            key = str(target)
            records = self.app.config_data.get("sparky_pack_digests", {})
            if not isinstance(records, dict):
                records = {}
            from sparky_ui_pack import remember_pack_digest, set_pack_active, recorded_legacy_digest, validate_legacy_activation
            legacy_digest = recorded_legacy_digest(game_dir, records)
            validate_legacy_activation(game_dir, legacy_digest)
            previous = records.get(key)
            if not previous and target.is_file() and not target.is_symlink() and not target.parent.is_symlink():
                digest = hashlib.sha256(read_existing_pack(target)).hexdigest()
                # Exact ZIP digests from successful official pack CI runs.
                if digest in {
                    "46891c6c51aeca38d38e30f5ae56ed72252a40e627a9093c3d7812dacabbba26",
                    "0629ac860965ebc13581c0bb375ae8f2098fc06f3e7acc4e0da0e6f9c1a1075c",
                }:
                    previous = digest
            result, digest = install_pack_verified(game_dir, version, expected_previous_sha256=previous)
            remember_pack_digest(self.app.config_data, result, digest, save_config)
            set_pack_active(game_dir, True, expected_legacy_sha256=legacy_digest)
            messagebox.showinfo("Sparky Visual",
                "Ресурспак установлен и включён для выбранной сборки. "
                "Для отключения используйте кнопку отключения оформления.",
                parent=self.app)
        except Exception as exc:
            messagebox.showerror("Sparky Visual", str(exc), parent=self.app)

    def disable_ice_pack(self):
        try:
            self._ensure_game_stopped_for_backup()
            from sparky_ui_pack import set_pack_active, recorded_legacy_digest
            game_dir, _loader, _version = self._active_mod_context()
            set_pack_active(game_dir, False, expected_legacy_sha256=recorded_legacy_digest(game_dir, self.app.config_data.get("sparky_pack_digests")))
            messagebox.showinfo("Sparky Visual", "Оформление отключено. Файлы ресурспаков сохранены.", parent=self.app)
        except Exception as exc:
            messagebox.showerror("Sparky Visual", str(exc), parent=self.app)

    def enable_sparky_ui(self):
        try:
            self._ensure_game_stopped_for_backup()
            from pathlib import Path
            from config import resource_path
            from sparky_ui_install import bundled_ui
            game_dir, loader, version = self._active_mod_context()
            root = str(Path(game_dir).resolve())
            if not messagebox.askyesno("Sparky UI", "Включить клиентское оформление для выбранной сборки Minecraft 1.21.11 Fabric? Другие сборки не изменятся.", parent=self.app):
                return
            from sparky_ui_pack import validate_legacy_activation, recorded_legacy_digest
            validate_legacy_activation(game_dir, recorded_legacy_digest(game_dir, self.app.config_data.get("sparky_pack_digests")))
            bundled_ui(game_dir, version, loader, resource_path("sparky-ui-bundle"))
            profiles = self.app.config_data.get("sparky_ui_profiles", {})
            if not isinstance(profiles, dict):
                profiles = {}
            profiles[root] = True
            self.app.config_data["sparky_ui_profiles"] = profiles
            save_config(self.app.config_data)
            messagebox.showinfo("Sparky UI", "Мод установлен. Ресурспак активируется при запуске этой сборки.", parent=self.app)
        except Exception as exc:
            messagebox.showerror("Sparky UI", str(exc), parent=self.app)

    def disable_sparky_ui(self):
        try:
            self._ensure_game_stopped_for_backup()
            import json
            from pathlib import Path
            from config import resource_path
            from sparky_ui_install import disable_client_mod, MOD_FILENAME
            from sparky_ui_pack import set_pack_active, recorded_legacy_digest, validate_legacy_activation
            game_dir, loader, version = self._active_mod_context()
            root = Path(game_dir).resolve()
            legacy_digest = recorded_legacy_digest(root, self.app.config_data.get("sparky_pack_digests"))
            validate_legacy_activation(root, legacy_digest)
            if (root / "mods" / MOD_FILENAME).exists():
                bundle = Path(resource_path("sparky-ui-bundle"))
                manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
                disable_client_mod(root, manifest["mod_sha256"])
            set_pack_active(root, False, expected_legacy_sha256=legacy_digest)
            profiles = self.app.config_data.get("sparky_ui_profiles", {})
            if isinstance(profiles, dict):
                profiles.pop(str(root), None)
            save_config(self.app.config_data)
            messagebox.showinfo("Sparky UI", "Оформление отключено. Другие моды сохранены.", parent=self.app)
        except Exception as exc:
            messagebox.showerror("Sparky UI", str(exc), parent=self.app)

    def configure_auto_backup_dialog(self):
        if getattr(self.app, "_auto_backup_running", False):
            messagebox.showinfo(
                "Автоматические копии",
                "Дождитесь завершения текущего резервного копирования.",
                parent=self.app,
            )
            return
        from backup_scheduler import configure_schedule, normalize_schedule, ALLOWED_INTERVALS
        settings = normalize_schedule(self.app.config_data.get("auto_world_backup"))
        if settings["enabled"]:
            enable = messagebox.askyesno(
                "Автоматические копии",
                "Автоматическое резервное копирование сейчас включено.\n\n"
                "Да — изменить интервал и оставить включённым.\nНет — выключить.",
                parent=self.app,
            )
            if not enable:
                settings = configure_schedule(
                    settings, enabled=False, interval_hours=settings["interval_hours"],
                )
                self.app.config_data["auto_world_backup"] = settings
                save_config(self.app.config_data)
                self.auto_backup_status.configure(text="Автокопирование выключено", text_color="#58788F")
                return
        interval = simpledialog.askstring(
            "Интервал резервного копирования",
            "Как часто создавать копии миров? Введите часы: 6, 12, 24, 48 или 72.",
            initialvalue=str(settings["interval_hours"]),
            parent=self.app,
        )
        if interval is None:
            return
        try:
            hours = int(interval)
            settings = configure_schedule(
                settings, enabled=True, interval_hours=hours,
            )
            self.app.config_data["auto_world_backup"] = settings
            save_config(self.app.config_data)
            self.auto_backup_status.configure(
                text=f"Автокопирование включено · каждые {hours} ч · до 7 копий на мир",
                text_color="#25834A",
            )
        except Exception as exc:
            messagebox.showerror("Автоматические копии", str(exc), parent=self.app)

    def _active_backup_game_dir(self):
        from game_engine import _resolve_profile
        return _resolve_profile(self.app.config_data)[2]

    def _ensure_game_stopped_for_backup(self):
        main_tabs = getattr(self.app, "main_tabs", None)
        if main_tabs and (getattr(main_tabs, "_launching", False) or getattr(main_tabs, "_addon_busy", False)):
            raise RuntimeError("Закройте Minecraft и дождитесь завершения установки дополнений.")

    def create_world_backup_dialog(self):
        try:
            self._ensure_game_stopped_for_backup()
            from world_backup import list_worlds, create_world_backup, inspect_world_backup
            game_dir = self._active_backup_game_dir()
            worlds = list_worlds(game_dir)
            if not worlds:
                messagebox.showinfo("Резервная копия", "В выбранной сборке пока нет сохранённых миров.")
                return
            names = [item["name"] for item in worlds]
            selected = simpledialog.askstring(
                "Резервная копия мира",
                "Введите точное название мира:\n\n" + "\n".join(names[:30]),
                parent=self.app,
            )
            if selected is None:
                return
            if selected not in names:
                raise ValueError("Мир с таким названием не найден в выбранной сборке.")
            path = filedialog.asksaveasfilename(
                title="Сохранить резервную копию мира",
                defaultextension=".zip",
                initialfile=f"{selected}-backup.zip",
                filetypes=[("ZIP архив", "*.zip")],
            )
            if not path:
                return
            archive = create_world_backup(game_dir, selected, path)
            report = inspect_world_backup(archive)
            size_mb = report["total_bytes"] / (1024 * 1024)
            messagebox.showinfo(
                "Резервная копия создана",
                f"Мир: {selected}\nФайлов: {report['file_count']}\nРазмер данных: {size_mb:.1f} МБ\n"
                f"SHA-256: {report['sha256']}",
            )
        except Exception as exc:
            messagebox.showerror("Резервная копия", str(exc))

    def restore_world_backup_dialog(self):
        try:
            self._ensure_game_stopped_for_backup()
            from world_backup import inspect_world_backup, restore_world_backup
            game_dir = self._active_backup_game_dir()
            source = filedialog.askopenfilename(
                title="Выберите резервную копию мира",
                filetypes=[("ZIP архив", "*.zip")],
            )
            if not source:
                return
            report = inspect_world_backup(source)
            if not messagebox.askyesno(
                "Восстановление мира",
                f"Архив проверен.\nФайлов: {report['file_count']}\n"
                f"Размер: {report['total_bytes'] / (1024 * 1024):.1f} МБ\n\n"
                "Восстановить мир? Существующий мир с таким именем не будет перезаписан.",
            ):
                return
            restored = restore_world_backup(game_dir, source)
            messagebox.showinfo("Мир восстановлен", f"Мир восстановлен в папку:\n{restored}")
        except Exception as exc:
            messagebox.showerror("Восстановление мира", str(exc))


    def show_world_backups_dialog(self):
        try:
            from world_backup import list_world_backups
            from pathlib import Path
            game_dir = self._active_backup_game_dir()
            default_folder = Path(game_dir) / "backups"
            folder = filedialog.askdirectory(
                title="Выберите папку с резервными копиями",
                initialdir=str(default_folder if default_folder.is_dir() else Path(game_dir)),
            )
            if not folder:
                return
            backups = list_world_backups(folder)
            if not backups:
                messagebox.showinfo("Резервные копии", "Проверенные ZIP-копии миров в этой папке не найдены.", parent=self.app)
                return
            lines = [f"Найдено проверенных копий: {len(backups)}", ""]
            for item in backups[:30]:
                modified = __import__("datetime").datetime.fromtimestamp(item["modified"]).strftime("%d.%m.%Y %H:%M")
                lines.append(
                    f"• {Path(item['path']).name} · {item['file_count']} файлов · "
                    f"{item['total_bytes'] / (1024 * 1024):.1f} МБ · {modified}"
                )
            messagebox.showinfo("Резервные копии миров", "\n".join(lines), parent=self.app)
        except Exception as exc:
            messagebox.showerror("Резервные копии", str(exc), parent=self.app)


    def show_performance_advice(self):
        """Show conservative hardware recommendations without changing game settings."""
        try:
            import psutil
            from performance_advisor import recommend_performance_profile
            memory = psutil.virtual_memory()
            result = recommend_performance_profile(
                memory.total, memory.available, psutil.cpu_count(logical=True) or 1
            )
            settings = result["settings"]
            lines = [
                f"Профиль: {result['label']}",
                f"Рекомендуемая память: {result['requested_ram_mb'] // 1024} ГБ",
                f"Доступно к выделению сейчас: {result['allocated_ram_mb'] // 1024} ГБ",
                f"Дальность прорисовки: {settings['render_distance']} чанков",
                f"Дальность симуляции: {settings['simulation_distance']} чанков",
                f"Частицы: {settings['particles']}",
                f"Облака: {settings['clouds']}",
            ]
            if result["warning"]:
                lines.append("\nВНИМАНИЕ: " + result["warning"])
            lines.append("\nЭто рекомендации. Настройки не изменены.")
            messagebox.showinfo("SPARKY · Производительность", "\n".join(lines))
        except Exception as exc:
            messagebox.showerror("Производительность", str(exc))

    def run_fps_diagnostics(self):
        """Inspect system pressure and Minecraft log symptoms; never invent an FPS number."""
        try:
            from performance_advisor import diagnose_fps
            game_dir, _loader, _version = self._active_mod_context()
            report = diagnose_fps(game_dir)
            rec = report["recommendation"]
            lines = [
                f"Рекомендуемый профиль: {rec['label']}",
                f"Загрузка CPU в момент проверки: {report['cpu_percent_sample']:.1f}%",
                f"Логических потоков: {report['cpu_cores']}",
                f"Свободная ОЗУ: {report['available_ram_gb']:.1f} ГБ",
                f"Рекомендуемая ОЗУ для игры: {rec['requested_ram_mb'] // 1024} ГБ",
                f"Дальность прорисовки: {rec['settings']['render_distance']} чанков",
                "",
                "НАЙДЕННЫЕ ПРИЗНАКИ:",
            ]
            if report["findings"]:
                lines.extend(f"• {item['message']}" for item in report["findings"])
            else:
                lines.append("Явных признаков перегрузки в доступных данных не найдено.")
            lines.extend(["", report["fps_note"], "Изменения настроек не применялись."])
            messagebox.showinfo("SPARKY · Диагностика FPS", "\n".join(lines), parent=self.app)
        except Exception as exc:
            messagebox.showerror("Диагностика FPS", str(exc), parent=self.app)

    def release_task(self, mods):
        import config
        from release_services import fetch_signed, stage_update, sync_mods
        from game_engine import _resolve_profile
        from pathlib import Path
        url = config.MODS_MANIFEST_URL if mods else config.RELEASE_MANIFEST_URL
        if not url or not config.PUBLISHER_PUBLIC_KEY or not config.TRUSTED_DOWNLOAD_HOSTS:
            messagebox.showwarning("Обновления", "Издатель ещё не настроил адрес и ключ подписанных загрузок.")
            return
        if self.app.main_tabs._launching:
            return
        if not messagebox.askyesno("Загрузка", "Проверить и загрузить подписанные файлы?"):
            return
        profile = None
        if mods:
            try:
                profile = _resolve_profile(self.app.config_data)
            except Exception as exc:
                messagebox.showerror("Профиль", str(exc))
                return
        self.app.main_tabs._launching = True
        self.app.main_tabs.play_button.configure(state="disabled")
        def worker():
            try:
                key, hosts = config.PUBLISHER_PUBLIC_KEY, config.TRUSTED_DOWNLOAD_HOSTS
                if mods:
                    version, loader, directory, _, _ = profile
                    count = sync_mods(fetch_signed(url, key, hosts), key, hosts, directory, version, loader)
                    result = f"Загружено модов: {count}"
                else:
                    path = stage_update(url, key, hosts, config.APP_VERSION, Path(config.GAME_DIR) / "updates")
                    result = f"Установщик сохранён: {path}. Закройте лаунчер перед установкой." if path else "У вас актуальная версия."
                self.app.dispatch_ui(lambda: messagebox.showinfo("Обновления", result))
            except Exception as exc:
                self.app.dispatch_ui(lambda msg=str(exc): messagebox.showerror("Обновления", msg))
            finally:
                self.app.dispatch_ui(self.app.main_tabs._restore_launch_button)
        threading.Thread(target=worker, daemon=True).start()

    def change_ram(self, val):
        ram = int(val)
        self.auto_ram_var.set(False)
        self.app.config_data["auto_ram"] = False
        self.app.config_data["ram_gb"] = ram
        self.ram_label.configure(text=f"Оперативная память (ОЗУ): {ram} ГБ")
        save_config(self.app.config_data)

    def toggle_auto_ram(self):
        is_auto = self.auto_ram_var.get()
        self.app.config_data["auto_ram"] = is_auto
        if is_auto:
            rec = get_recommended_ram()
            self.app.config_data["ram_gb"] = rec
            self.ram_slider.set(rec)
            self.ram_label.configure(text=f"Оперативная память (ОЗУ): {rec} ГБ (Авто)")
        save_config(self.app.config_data)

    def set_preset(self, mode):
        from game_engine import _resolve_profile
        if self.app.main_tabs._launching:
            messagebox.showwarning("Настройки", "Сначала завершите игру.")
            return
        try:
            apply_graphics_preset(mode, _resolve_profile(self.app.config_data)[2])
        except Exception as exc:
            messagebox.showerror("Настройки", str(exc))
            return
        messagebox.showinfo("Пресет применён", "Настройки графики в options.txt успешно обновлены!")


    def apply_recommended_graphics(self):
        """Apply a conservative hardware-based graphics recommendation on request."""
        from features import recommend_graphics_preset
        import psutil
        try:
            memory = psutil.virtual_memory()
            mode = recommend_graphics_preset(
                memory.total / (1024 ** 3),
                psutil.cpu_count(logical=True) or 1,
            )
            if not messagebox.askyesno(
                "Рекомендация графики",
                f"Для вашего ПК рекомендован режим {'Максимум FPS' if mode == 'fps' else 'Красивая графика'}.\n"
                "Применить настройки? Игра должна быть закрыта."
            ):
                return
            self.set_preset(mode)
        except Exception as exc:
            messagebox.showerror("Оптимизация графики", str(exc))

    def run_system_check(self):
        result = run_preflight(21)
        lines = []
        for item in result["checks"]:
            marker = "OK" if item["ok"] else ("ВНИМАНИЕ" if item["severity"] == "warning" else "ОШИБКА")
            lines.append(f"{marker} · {item['title']}: {item['detail']}")
        lines.append(f"\nРекомендуемое выделение RAM: {result['recommended_ram_gb']} ГБ")
        body = "\n".join(lines)
        if result["ready"]:
            messagebox.showinfo("SPARKY · Проверка системы", "Компьютер прошёл предварительную проверку.\n\n" + body)
        elif result["ok"]:
            messagebox.showwarning("SPARKY · Есть рекомендации", "Критических ошибок нет, но перед игрой проверьте предупреждения.\n\n" + body)
        else:
            messagebox.showerror("SPARKY · Требуется настройка", body)

    def analyze_last_crash(self):
        try:
            directory, _, _ = self._active_mod_context()
            report = recovery_report(directory)
            name, findings = report["report"], report["findings"]
            details = "\n\n".join(
                f"{item['category'].upper()}: {item['advice']}" for item in findings
            )
            messagebox.showinfo(
                "Анализ Minecraft",
                (f"Отчёт: {name}\n\n" if name else "") + details
            )
        except Exception as exc:
            messagebox.showerror("Анализ Minecraft", str(exc))

    def audit_game_files(self):
        from game_engine import _resolve_profile, _installed_version_id
        from installation_audit import audit_installation
        if getattr(self, "_sparky_audit_running", False):
            return
        try:
            version, loader, directory, _, _ = _resolve_profile(self.app.config_data)
            version_id = _installed_version_id(directory, version, loader)
            if not version_id:
                messagebox.showwarning("Sparky Repair", "Установленная версия сборки не найдена.")
                return
        except Exception as exc:
            messagebox.showerror("Sparky Repair", str(exc))
            return
        import queue
        results = queue.Queue()
        self._sparky_audit_running = True
        def worker():
            try:
                results.put((True, audit_installation(directory, version_id)))
            except Exception as exc:
                results.put((False, str(exc)))
        def poll():
            try:
                ok, result = results.get_nowait()
            except queue.Empty:
                self.app.after(150, poll)
                return
            self._sparky_audit_running = False
            if not ok:
                messagebox.showerror("Sparky Repair", result, parent=self.app)
            elif result:
                report = f"Sparky Repair · Minecraft {version_id}\nВсего замечаний: {len(result)}\n\n" + "\n".join(result) + "\n\nФайлы не изменялись."
                window = ctk.CTkToplevel(self.app)
                window.title("Sparky Repair · результаты")
                window.geometry("640x450")
                window.transient(self.app)
                details = ctk.CTkTextbox(window, wrap="word")
                details.pack(fill="both", expand=True, padx=14, pady=14)
                details.insert("1.0", report)
                details.configure(state="disabled")
                def copy_report():
                    window.clipboard_clear()
                    window.clipboard_append(report)
                ctk.CTkButton(window, text="Копировать отчёт", command=copy_report).pack(pady=(0,12))
            else:
                messagebox.showinfo("Sparky Repair", "Проверка основных файлов завершена. Замечаний нет. Файлы не изменялись.", parent=self.app)
        threading.Thread(target=worker, daemon=True).start()
        self.app.after(150, poll)

    def check_mods(self):
        from game_engine import _resolve_profile
        from mod_diagnostics import inspect_mods
        try:
            _, loader, directory, _, _ = _resolve_profile(self.app.config_data)
            issues = inspect_mods(directory, loader)
            if issues:
                messagebox.showwarning("Проверка модов", "\n".join(f"{name}: {reason}" for name, reason in issues[:30]))
            else:
                messagebox.showinfo("Проверка модов", "При базовой проверке проблем не обнаружено.")
        except Exception as exc:
            messagebox.showerror("Проверка модов", str(exc))

    def export_diagnostics(self):
        path = filedialog.asksaveasfilename(
            title="Сохранить отчёт Sparky Launcher",
            defaultextension=".txt",
            initialfile="sparky-launcher-diagnostics.txt",
            filetypes=[("Текстовый файл", "*.txt")],
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as stream:
                stream.write(build_diagnostic_report())
            messagebox.showinfo("Отчёт сохранён", "Отчёт создан. В нём нет токенов и паролей.")
        except OSError as exc:
            messagebox.showerror("Ошибка", f"Не удалось сохранить отчёт: {exc}")


    def export_support_bundle(self):
        path = filedialog.asksaveasfilename(
            title="Создать пакет диагностики Sparky Launcher",
            defaultextension=".zip",
            initialfile="sparky-support-bundle.zip",
            filetypes=[("ZIP архив", "*.zip")],
        )
        if not path:
            return
        try:
            from diagnostic_export import export_support_bundle
            logs = []
            log_dir = os.path.join(GAME_DIR, "logs")
            if os.path.isdir(log_dir):
                logs.extend(sorted(
                    (os.path.join(log_dir, name) for name in os.listdir(log_dir)
                     if name.lower().endswith(".log")),
                    key=lambda item: os.path.getmtime(item),
                    reverse=True,
                )[:3])
            crash_dir = os.path.join(GAME_DIR, "crash-reports")
            if os.path.isdir(crash_dir):
                logs.extend(sorted(
                    (os.path.join(crash_dir, name) for name in os.listdir(crash_dir)
                     if name.lower().endswith(".txt")),
                    key=lambda item: os.path.getmtime(item),
                    reverse=True,
                )[:2])
            export_support_bundle(path, build_diagnostic_report(), logs, str(Path.home()))
            messagebox.showinfo(
                "Пакет создан",
                "Архив диагностики создан. Перед отправкой откройте его и проверьте содержимое.",
            )
        except Exception as exc:
            messagebox.showerror("Пакет диагностики", str(exc))

    def check_java(self):
        from game_engine import _resolve_profile
        from java_runtime import required_java_for_version, java_major
        try:
            version, _, directory, _, custom_java = _resolve_profile(self.app.config_data)
            from runtime_install import read_java_spec
            spec = read_java_spec(version, directory)
            required = spec[1] if spec else required_java_for_version(version)
            if custom_java and java_major(custom_java) == required:
                info = {"ok": True, "path": custom_java, "message": f"Java {required} готова к запуску."}
            else:
                info = inspect_java(required)
        except (ValueError, RuntimeError, OSError) as exc:
            messagebox.showerror("Проверка Java", str(exc))
            return
        title = "Java готова" if info["ok"] else "Проблема с Java"
        if info["ok"]:
            messagebox.showinfo(title, f"{info['message']}\n\nПуть: {info['path']}")
        else:
            messagebox.showwarning(title, info["message"] + (f"\n\nНайденный путь: {info['path']}" if info["path"] else ""))

    @staticmethod
    def open_folder(path):
        os.makedirs(path, exist_ok=True)
        try:
            if sys.platform == "win32":
                os.startfile(path)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", path])
            else:
                subprocess.Popen(["xdg-open", path])
        except (OSError, AttributeError) as exc:
            messagebox.showerror("Не удалось открыть папку", str(exc))

    def do_import(self):
        ok, msg = import_from_default_minecraft()
        messagebox.showinfo("Импорт настроек", msg)

    def do_repair(self):
        if messagebox.askyesno("Починка клиента", "Переместить системные папки игры (assets, libraries, versions) в repair-backups для последующей переустановки? Это может занять дополнительное место на диске. Ваши миры, скриншоты и ресурспаки сохранятся."):
            from game_engine import _resolve_profile
            try:
                self._ensure_game_stopped_for_backup()
                backup = repair_client_files(_resolve_profile(self.app.config_data)[2])
                from game_engine import _INSTALLED_VERSION_CACHE
                _INSTALLED_VERSION_CACHE.clear()
            except Exception as exc:
                messagebox.showerror("Ошибка ремонта", str(exc))
                return
            messagebox.showinfo("Готово", f"Системные файлы сохранены в:\n{backup}\n\nНажмите «Играть» для переустановки клиента." if backup else "Системные папки отсутствуют. Нажмите «Играть» для установки клиента.")
