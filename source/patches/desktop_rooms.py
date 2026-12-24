"""Native room list inside Communication; no webview or external links."""
import tkinter as tk
from tkinter import messagebox

from desktop_shell import ACTION, BG, MUTED, SOFT, button, ctk, label, icon
from native_rooms import PublicRoom, genre_directory
from sparky_identity import ProjectError


def search_key(text):
    return " ".join(text.replace("№", " ").casefold().split())


class RoomList:
    def __init__(self, social):
        self.social = social
        self.call = self.timer = None
        self.folders = {}
        self.genre = ""
        self.name = self.warning = ""
        self.last = None

    def enabled(self, value):
        s = self.social
        if value and "rooms" not in s.buttons:
            search = s.buttons["search"]
            tab = button(search.master, "Комнаты", lambda: s.select("rooms"), border_spacing=9)
            tab.pack(side="left", before=search, padx=(0, 5))
            s.buttons["rooms"] = tab
        elif not value and "rooms" in s.buttons:
            s.buttons.pop("rooms").destroy()
            self.folders = {}
            self.detach()

    def detach(self):
        s = self.social
        if s.view != "rooms":
            return
        self.close()
        self.genre = ""
        self.folders = {}
        s.view, s.query = "friends", ""
        s.search.delete(0, "end")
        s.search.configure(placeholder_text="Никнейм или Sparky ID · Enter для поиска")
        if s.snapshot:
            s.render()
        else:
            s._highlight()
            s._clear()

    def schedule(self):
        if self.timer is not None:
            self.social.app.after_cancel(self.timer)
        self.timer = self.social.app.after(7000, self.refresh)

    def close(self):
        s = self.social
        if self.timer is not None:
            s.app.after_cancel(self.timer)
            self.timer = None
        call, self.call = self.call, None
        self.last = None
        self.warning = ""
        if call:
            call.hang_up()
        if not s.search.winfo_manager():
            s.search.pack(fill="x", padx=18, before=s.status)

    def refresh(self):
        s = self.social
        if not s.account or s.view != "rooms" or self.call or s.app._closing:
            return
        if s.busy:
            self.schedule()
            return

        def ready(folders):
            if s.view == "rooms" and not self.call:
                if self.folders != folders or self.warning:
                    self.folders = folders
                    if self.genre and self.genre not in folders:
                        self.choose("")
                    else:
                        self.render(preserve_scroll=True)
                self.schedule()

        def failed(message):
            if s.view == "rooms" and not self.call:
                self.folders = {}
                s._clear()
                s.status.configure(text=message)
                self.schedule()

        s._run(genre_directory, ready, failed)

    def choose(self, name):
        s = self.social
        if s.view != "rooms" or self.call or (name and name not in self.folders):
            return
        self.genre = name
        self.warning = ""
        if not name or not any(c.isdigit() for c in s.search.get()):
            s.search.delete(0, "end")
        s.search.configure(placeholder_text="Поиск комнат" if name else "Поиск жанров и комнат")
        self.render()

    def render(self, *, preserve_scroll=False):
        s = self.social
        if s.view != "rooms":
            return
        if self.call:
            self.active()
            return
        canvas = s.list._parent_canvas
        scroll = canvas.yview()[0] if preserve_scroll else 0
        s._clear()
        query = search_key(s.search.get())
        s.status.configure(text=self.warning or "При входе микрофон выключен. Твой ник увидят участники комнаты.")
        shown = 0
        if self.genre:
            bar = ctk.CTkFrame(s.list, fg_color="transparent")
            bar.pack(fill="x", pady=(0, 6))
            button(bar, "← Жанры", lambda: self.choose(""), outline=True, width=100).pack(side="left")
            label(bar, self.genre, 16, True).pack(side="left", padx=14)
            for room, title, count, capacity, glyph in self.folders.get(self.genre, ()):
                if query not in search_key(title):
                    continue
                callback = None if count == capacity else lambda r=room, t=title: self.enter(r, t)
                self.row(title, f"{count} из {capacity}", glyph, "Войти", callback)
                shown += 1
        else:
            label(s.list, "Жанры", 16, True).pack(anchor="w", pady=(0, 6))
            for name, rooms in self.folders.items():
                if query and not any(query in search_key(r[1]) for r in rooms):
                    continue
                online = sum(r[2] for r in rooms)
                self.row(name, f"{len(rooms)} комнат · {online} онлайн", rooms[0][-1],
                         "Открыть", lambda n=name: self.choose(n))
                shown += 1
        if query and not shown:
            s.status.configure(text="Комнаты не найдены.")
        if scroll:
            s.list.update_idletasks()
            canvas.yview_moveto(scroll)

    def row(self, title, detail, glyph, action, callback):
        row = ctk.CTkFrame(self.social.list, fg_color=BG, corner_radius=12)
        row.pack(fill="x", pady=4)
        if callback is None:
            label(row, "Занято", 14, True, color=MUTED).pack(side="right", padx=40)
        else:
            button(row, action, callback, primary=True, width=100).pack(side="right", padx=14)
        label(row, "", image=icon(glyph, 26)).pack(side="left", padx=(17, 13), pady=14)
        label(row, title, 16, True).pack(anchor="w", pady=(10, 0))
        label(row, detail, 13, color=MUTED).pack(anchor="w", pady=(0, 10))

    def enter(self, room, title):
        s = self.social
        if self.call or not s.account or s.view != "rooms":
            return
        panel = s.shell.chat.voice
        if panel.call or panel.invite:
            s.status.configure(text="Сначала заверши текущий звонок.")
            return

        def notify(state):
            def update():
                if self.call is not driver:
                    return
                if state in ("ended", "expired", "failed"):
                    self.close()
                    if state == "expired":
                        s._guest("Сеанс завершён. Войди в Sparky ID ещё раз.")
                        return
                    self.warning = "Не удалось подключиться. Проверь доступность комнаты." if state == "failed" else ""
                    self.render()
                    self.refresh()
                elif state == "no_mic":
                    self.warning = "Микрофон недоступен. Ты можешь слушать."
                    self.active()
                elif state == "members":
                    self.active()
            s.app.dispatch_ui(update)

        try:
            driver = PublicRoom(s.client, s.session_lock, s.cancel, room, notify)
            self.call, self.name, self.warning = driver, title, ""
            s.search.pack_forget()
            self.active()
            driver.start()
        except (ProjectError, RuntimeError):
            self.close()
            self.warning = "Не удалось войти в комнату."
            self.render()

    def leave(self):
        self.close()
        self.render()
        self.refresh()

    def toggle(self):
        if self.call:
            self.warning = ""
            self.call.mute(not self.call.muted.is_set())
            self.active()

    def active(self):
        s, call = self.social, self.call
        if not call or s.view != "rooms":
            return
        members = call.voice.members
        muted = call.muted.is_set()
        speaking = getattr(call.audio, "speaking", frozenset())
        state = (members, muted, self.warning, speaking)
        if self.last == state:
            return
        self.last = state
        s._clear()
        s.status.configure(text=self.warning or (f"{self.name} · {len(members)} из 6" if members else "Подключение…"))
        bar = ctk.CTkFrame(s.list, fg_color=SOFT, corner_radius=12)
        bar.pack(fill="x", pady=(0, 9))
        label(bar, "Голосовая комната", 16, True).pack(side="left", padx=14, pady=14)
        button(bar, "Выйти", self.leave, outline=True, width=94).pack(side="right", padx=12)
        if members:
            button(bar, "Включить микрофон" if muted else "Выключить микрофон",
                   self.toggle, primary=True, width=180).pack(side="right")
        for uid, name, off, _ in sorted(members, key=lambda member: member[0] != s.account.id):
            mine = uid == s.account.id
            if mine:
                off = muted
            row = ctk.CTkFrame(s.list, fg_color=BG, corner_radius=12)
            row.pack(fill="x", pady=4)
            if not mine:
                action = button(row, "•••", None, outline=True, width=42)
                action.configure(command=lambda u=uid, n=name, anchor=action: self.options(u, n, anchor))
                action.pack(side="right", padx=14)
            label(row, "", image=icon("profile", 26)).pack(side="left", padx=(17, 13), pady=14)
            label(row, "Вы" if mine else name[:36], 16, True).pack(anchor="w", pady=(10, 0))
            status = "Микрофон выключен" if off else "Говорит" if uid in speaking else "Микрофон включён"
            label(row, status, 13, color=ACTION if status == "Говорит" else MUTED).pack(anchor="w", pady=(0, 10))

    def options(self, uid, name, anchor):
        s, call = self.social, self.call
        menu = tk.Menu(s.app, tearoff=False)
        def act(block):
            text = f"Заблокировать {name} и выйти из комнаты?" if block else f"Пожаловаться на поведение {name} в комнате?"
            if not messagebox.askyesno("Голосовая комната", text, parent=s.app) or call is not self.call or s.busy:
                return
            title = self.name
            def submit(client):
                client._require_account()
                if block:
                    client._request("PUT", "/api/project/friends/blocks/" + uid, json={})
                else:
                    client._request("POST", "/api/project/friends/v4/reports/" + uid,
                                    json={"reason": "abuse", "details": f"Голосовая комната «{title}»"})
            def done(_):
                if call is self.call:
                    if block:
                        self.leave()
                    else:
                        self.warning = "Жалоба отправлена модератору."
                        self.active()
            s._run(submit, done, lambda message: s.status.configure(text=message))
        menu.add_command(label="Пожаловаться", command=lambda: act(False))
        menu.add_command(label="Заблокировать", command=lambda: act(True))
        try:
            menu.tk_popup(anchor.winfo_rootx(), anchor.winfo_rooty()+anchor.winfo_height())
        finally:
            menu.grab_release()
