"""Native Sparky ID controls. Friend lists stay in memory."""
from threading import Event, Lock, Thread
from tkinter import messagebox
import webbrowser

import customtkinter as ctk

from desktop_groups import GroupList
from desktop_rooms import RoomList
from desktop_shell import ACTION, BG, INK, LINE, MUTED, PANEL, SOFT, button, font, label, update_widget
from sparky_identity import ProjectError, SessionEnded, SparkyID

PRESENCE = {"online": "В сети", "away": "Отошёл", "dnd": "Не беспокоить"}
GUEST = "Войдите в Sparky ID, чтобы увидеть друзей."


class DesktopFriends:
    def __init__(self, shell, page):
        self.shell, self.app = shell, shell.app
        self.persistent = False
        self.restoring = False
        self.client = None
        self.session_lock = Lock()
        self.cancel = Event()
        self.busy = False
        self.account = None
        self.snapshot = None
        self.view = "friends"
        self.query = ""
        self.page = page
        controls = ctk.CTkFrame(page, fg_color="transparent")
        controls.pack(fill="x", padx=18, pady=(16, 8))
        self.groups = GroupList(self)
        self.rooms = RoomList(self)
        self.buttons = {}
        for key, name in (("friends", "Мои друзья"), ("incoming", "Заявки"), ("groups", "Группы"), ("search", "Найти")):
            btn = button(controls, name, lambda view=key: self.select(view), border_spacing=9)
            btn.pack(side="left", padx=(0, 5))
            self.buttons[key] = btn
        self.login_button = button(controls, "Войти в Sparky ID", self.account_action, primary=True, border_spacing=10)
        self.login_button.pack(side="right")
        self.refresh_button = button(controls, "Обновить", self.refresh)
        self.refresh_button.pack(side="right", padx=8)
        self.search = ctk.CTkEntry(page, placeholder_text="Никнейм или Sparky ID · Enter для поиска",
                                   fg_color=BG, text_color=INK, placeholder_text_color=MUTED, height=39,
                                   border_color=LINE, border_width=1, font=font(14))
        self.search.pack(fill="x", padx=18)
        self.search.bind("<Return>", lambda e: self.rooms.render() if self.view == "rooms" else
                         self.groups.render() if self.view == "groups" else self.find(self.search.get()))
        self.search.bind("<KeyRelease>", lambda _: self.rooms.render() if self.view == "rooms" else
                         self.groups.render() if self.account and self.view == "groups" and not self.busy else None)
        self.status = label(page, GUEST, color=MUTED)
        self.status.pack(fill="x", padx=20, pady=10)
        self.list = ctk.CTkScrollableFrame(page, fg_color=PANEL, corner_radius=0,
                                          scrollbar_button_color=LINE, scrollbar_button_hover_color=MUTED)
        self.list.pack(fill="both", expand=True, padx=14, pady=(0, 12))
        self._guest()
        self.timer = self.app.after(30000, self._tick)

    def _tick(self):
        if self.app._closing:
            return
        if self.account and not self.busy:
            self.refresh()
        self.timer = self.app.after(30000, self._tick)

    def _clear(self):
        self._people_layout = self._group_layout = None
        self._presence_labels = {}
        self._group_details = []
        for row in self.list.winfo_children():
            row.destroy()
        self.list._parent_canvas.yview_moveto(0)

    def _guest(self, message=GUEST):
        if hasattr(self.shell, "chat"):
            self.shell.chat.voice.close()
            if self.shell.chat.active:
                self.shell.chat.close()
        if hasattr(self.shell, "account_pages"):
            self.shell.account_pages.clear()
        self._after_login = None
        self.account = self.client = self.snapshot = None
        self.busy = False
        self.groups.rows = ()
        self.rooms.enabled(False)
        self.search.configure(placeholder_text="Никнейм или Sparky ID · Enter для поиска")
        self.view, self.query = "friends", ""
        self.search.delete(0, "end")
        self._clear()
        self.shell.account_button.configure(text="Войти")
        self.shell.bell.configure(text="")
        self.shell.online(message=GUEST)

        self.login_button.configure(text="Войти в Sparky ID", command=self.account_action)
        self.buttons["incoming"].configure(text="Заявки")
        self.status.configure(text=message)
        self._highlight()

    def _highlight(self):
        for key, btn in self.buttons.items():
            update_widget(btn, fg_color=SOFT if self.view == key else "transparent",
                          text_color=ACTION if self.view == key else INK)

    def _run(self, task, success, failure=None):
        if self.busy or self.client is None:
            return
        self.busy = True
        client, cancel = self.client, self.cancel

        def deliver(value, error):
            if cancel.is_set() or self.app._closing or client is not self.client:
                return
            self.busy = False
            if error is None:
                success(value)
            elif not self.account or isinstance(error, SessionEnded):
                self.shell.close_pages()
                self.app.show_tab("friends")
                self._guest(str(error))
                if failure is not None:
                    failure(str(error))
            elif failure is not None:
                failure(str(error))
            else:
                self.status.configure(text=str(error))
                self._clear()
                self.snapshot = None
                self.shell.online(message="Список друзей временно недоступен.")
                self.buttons["incoming"].configure(text="Заявки")
                self.shell.bell.configure(text="")

        def worker():
            value = error = None
            try:
                with self.session_lock:
                    if cancel.is_set():
                        return
                    value = task(client)
            except ProjectError as exc:
                error = exc
            except Exception:
                error = ProjectError("Не удалось завершить действие. Попробуйте ещё раз.")
            self.app.dispatch_ui(lambda: deliver(value, error))

        Thread(target=worker, daemon=True, name="sparky-id").start()

    def authenticated_download(self, start):
        """Bind one requested download to the currently confirmed desktop session."""
        if not self.account:
            if self.busy:
                # The update prompt can arrive while Telegram is still open.
                # Keep only one request, scoped to this login attempt.
                if self.client is not None and not self.cancel.is_set() and self._after_login is None:
                    self._after_login = lambda: self.authenticated_download(start)
                self.app.show_tab("friends")
                return
            self.account_action(after_login=lambda: self.authenticated_download(start))
            return
        client, cancel = self.client, self.cancel

        def get(url, **options):
            with self.session_lock:
                if cancel.is_set() or self.client is not client:
                    raise SessionEnded("Загрузка отменена после выхода из Sparky ID.")
                try:
                    return client.installer_get(url, **options)
                except SessionEnded:
                    self.app.dispatch_ui(lambda: self.sign_out() if self.client is client else None)
                    raise
        start(get)

    def restore_login(self):
        self.persistent = True
        self.restoring = True
        self.client, self.cancel = SparkyID(persistent=True), Event()

        def restore(client):
            try:
                return client.restore()
            except Exception:
                # A temporary outage must not revoke a valid stored session.
                client.close()
                return None

        def ready(account):
            self.restoring = False
            if account is not None:
                self._signed_in(account)
                return
            resume = self._after_login
            self._guest()
            if resume:
                self.account_action(after_login=resume)

        self._run(restore, ready)

    def account_action(self, after_login=None):
        if self.account:
            self.shell.navigate("profile")
            return
        self.app.show_tab("friends")
        if self.busy:
            if self.restoring and self._after_login is None:
                self._after_login = after_login or (lambda: None)
            return
        self.client, self.cancel = SparkyID(persistent=self.persistent is True), Event()
        self._after_login = after_login
        cancel = self.cancel
        self.status.configure(text="Открываем Sparky ID…")
        self.login_button.configure(text="Отменить вход", command=self.sign_out)
        self.shell.account_button.configure(text="Вход…")

        def show_pairing(url, pin):
            result = Event()
            opened = []
            def display():
                if self.cancel is cancel and not cancel.is_set() and not self.account:
                    self.status.configure(text=f"Код Лаунчера  {pin[:4]} {pin[4:]}  ·  Введите на sparky-project.online в течение 5 минут.")
                    if self.shell.open_page(url, "login"):
                        self.app.page_title.configure(text=f"Sparky ID   ·   {pin[:4]} {pin[4:]}")
                        opened.append(True)
                result.set()
            self.app.dispatch_ui(display)
            return result.wait(15) and bool(opened)

        self._run(lambda client: client.login_available(show_pairing, webbrowser.open, cancel), self._signed_in)

    def _signed_in(self, user):
        if self.shell.current == "login":
            self.shell.close_pages()
            self.app.show_tab("friends")
        self.account = user
        name = user.username if len(user.username) <= 16 else user.username[:15] + "…"
        self.shell.account_button.configure(text=name)

        self.login_button.configure(text="Выйти на устройстве", command=self.sign_out)
        resume, self._after_login = self._after_login, None
        self.refresh()
        if hasattr(self.shell, "chat"):
            self.shell.chat.voice.listen()
        if resume is not None:
            resume()

    def sign_out(self, closing=False):
        self._after_login = None
        client = self.client
        self.cancel.set()
        self.rooms.close()
        if hasattr(self.shell, "chat"):
            self.shell.chat.voice.close()
        if self.shell.host or self.shell.current in ("profile", "achievements", "notifications", "messages"):
            self.shell.close_pages()
            if not closing:
                self.app.show_tab("friends")
        if not closing:
            self._guest()
        if client:
            if closing:
                # The OS vault (when available) outlives the process, not the server session.
                if self.session_lock.acquire(blocking=False):
                    try:
                        client.close()
                    finally:
                        self.session_lock.release()
                return

            def revoke():
                with self.session_lock:
                    try:
                        client.forget()
                    except Exception:
                        self.app.dispatch_ui(lambda: self.status.configure(
                            text="Хранилище недоступно. Проверьте выход в настройках Sparky ID.") if not self.client else None)
                    try:
                        client.logout()
                    except ProjectError:
                        if not closing:
                            self.app.dispatch_ui(lambda: self.status.configure(
                                text="Сеанс удалён на устройстве. Сервер не подтвердил выход.") if not self.client else None)
            Thread(target=revoke, daemon=False, name="sparky-logout").start()

    def select(self, view):
        if self.busy:
            return
        if self.view == "rooms":
            if view == "rooms":
                return
            self.rooms.detach()
        if view == "rooms":
            if view not in self.buttons or not self.account:
                return
            self.view, self.query = view, ""
            self._highlight()
            self.search.delete(0, "end")
            self.search.configure(placeholder_text="Поиск жанров и комнат")
            self._clear()
            self.status.configure(text="Синхронизация…")
            self.rooms.refresh()
            return
        self.search.configure(placeholder_text="Найти группу" if view == "groups"
                              else "Никнейм или Sparky ID · Enter для поиска")
        if view == "search":
            if self.view == "groups":
                self.search.delete(0, "end")
            self.find(self.search.get())
            return
        self.view, self.query = view, ""
        self._highlight()
        self.search.delete(0, "end")
        if view == "groups":
            self._clear()
            self.groups.rows = ()
            self.status.configure(text="Синхронизация…" if self.account else GUEST)
            self.groups.refresh()
        elif self.snapshot:
            self.render()
        else:
            self.refresh()

    def find(self, text):
        if self.busy:
            return
        self.rooms.detach()
        self.view, self.query = "search", text.strip()
        self._highlight()
        self.search.delete(0, "end")
        self.search.insert(0, self.query)
        self.search.focus_set()
        if not self.account:
            self.status.configure(text=GUEST)
            return
        self._clear()
        if not self.query:
            self.status.configure(text="Введите никнейм или номер Sparky ID и нажмите Enter.")
            return
        self.refresh()

    def refresh(self, change=None):
        if not self.account or self.busy:
            return
        active = self.shell.current == "friends" and self.app.state() != "iconic"
        if self.view == "rooms" and not change:
            if active:
                self.rooms.refresh()
            return
        if active and self.view == "groups" and not change and self.snapshot:
            self.groups.refresh()
            return
        query = self.query if active else ""
        previous = self.snapshot
        if not previous or change:
            self.status.configure(text="Синхронизация…")

        def fetch(client):
            if change:
                client.change(*change)
            if active:
                client.heartbeat()
            return client.people(), client.incoming(), client.people(query) if query else (), client.unread()

        def ready(snapshot):
            self.snapshot = snapshot
            friends, incoming, _, unread = snapshot
            update_widget(self.shell.bell, text=("99+" if unread > 99 else str(unread)) if unread else "")
            update_widget(self.buttons["incoming"], text=f"Заявки · {len(incoming)}" if incoming else "Заявки")
            self.shell.online(friends)
            if snapshot != previous or change or self.view == "search":
                self.render()
        self._run(fetch, ready)

    def render(self):
        if self.view == "rooms":
            self.rooms.render()
            return
        self._highlight()
        if self.view == "groups":
            self.groups.render()
            return
        index = {"friends": 0, "incoming": 1, "search": 2}[self.view]
        rows = self.snapshot[index]
        empty = ("Пока нет друзей. Найдите игрока по никнейму или Sparky ID.",
                 "Новых заявок нет.", "Никого не найдено." if self.query else "Введите никнейм или Sparky ID.")
        update_widget(self.status, text=f"{self.account.username} · Sparky ID {self.account.id}     ·     {len(rows)}"
                              if rows else empty[index])
        # Unread counters and presence are independent of pagination and row actions.
        layout = self.view, tuple((p.account, p.relationship, p.request_id, p.retry) for p in rows)
        if self._people_layout == layout:
            for person in rows:
                status = self._presence_labels.get(person.account.id)
                if status is not None:
                    update_widget(status, text=self._presence_text(person))
            return
        self._clear()
        self._people_layout = layout
        self._draw_page(0)

    @staticmethod
    def _presence_text(person):
        return f"Sparky ID {person.account.id}   ·   {PRESENCE.get(person.presence, 'Не в сети')}"

    def _current_person(self, uid):
        if self.snapshot and self.view in ("friends", "incoming", "search"):
            index = {"friends": 0, "incoming": 1, "search": 2}[self.view]
            return next((p for p in self.snapshot[index] if p.account.id == uid), None)

    def _draw_page(self, offset):
        index = {"friends": 0, "incoming": 1, "search": 2}[self.view]
        rows = self.snapshot[index]
        for person in rows[offset:offset+25]:
            row = ctk.CTkFrame(self.list, fg_color="transparent")
            row.pack(fill="x", padx=3, pady=5)
            info = ctk.CTkFrame(row, fg_color="transparent")
            info.pack(side="left")
            title = person.account.username
            label(info, title[:26] + ("…" if len(title)>26 else ""), 16, True).pack(anchor="w")
            status = label(info, self._presence_text(person), 13, color=MUTED)
            status.pack(anchor="w")
            self._presence_labels[person.account.id] = status

            def command(title, action, uid=person.account.id):
                def change():
                    person = self._current_person(uid)
                    if person is None:
                        return
                    if action == "remove" and not messagebox.askyesno(
                            "Удалить из друзей", f"Удалить {person.account.username} из друзей на всех устройствах?",
                            parent=self.app):
                        return
                    self.refresh((action, person))
                button(row, title, change, outline=True, border_spacing=9).pack(side="right", padx=4)
            if person.relationship == "incoming":
                command("Отклонить", "declined")
                command("Принять", "accepted")
            elif person.relationship == "accepted":
                command("Удалить", "remove")
                button(row, "Написать", lambda uid=person.account.id: self.message(self._current_person(uid)), "friends").pack(side="right", padx=6)
            elif person.relationship == "none" or person.retry:
                command("Добавить", "request")
            else:
                label(row, "Заявка отправлена" if person.relationship == "outgoing" else "Заявка отклонена",
                      color=MUTED).pack(side="right")
            ctk.CTkFrame(self.list, height=1, fg_color=LINE).pack(fill="x", pady=3)
        if offset + 25 < len(rows):
            def more():
                next_button.destroy()
                self._draw_page(offset + 25)
            next_button = button(self.list, "Показать ещё", more, outline=True)
            next_button.pack(pady=8)

    def message(self, person):
        if not self.account or not self.snapshot or person not in self.snapshot[0]:
            return
        self.shell.chat.open(person)

    def wallet(self):
        if not self.account:
            self.app.show_tab("friends")
            return
        if self.busy:
            return
        self._run(lambda client: client.wallet(),
                  lambda text: messagebox.showinfo("Спарки", text, parent=self.app))
