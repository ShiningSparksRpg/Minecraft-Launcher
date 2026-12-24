"""Desktop group list inside the existing Friends workspace."""
from tkinter import messagebox, simpledialog

import customtkinter as ctk

from desktop_shell import BG, MUTED, button, label, update_widget
import native_groups


class GroupList:
    def __init__(self, social):
        self.social = social
        self.rows = ()

    def refresh(self, action=None):
        s = self.social
        if not s.account or s.busy or s.view != "groups":
            return
        if action:
            s.status.configure(text="Синхронизация…")

        def fetch(client):
            if action:
                action(client)
            else:
                client.heartbeat()
            return native_groups.groups(client)

        def ready(rows):
            if s.view == "groups":
                self.rows = rows
                self.render()

        def failed(message):
            if s.view == "groups":
                self.rows = ()
                s._clear()
                s.status.configure(text=message)

        s._run(fetch, ready, failed)

    def render(self):
        s = self.social
        query = s.search.get().strip().casefold()
        rows = [g for g in self.rows if query in g.title.casefold()]
        pending = sum(g.pending for g in rows)
        update_widget(s.status, text=f"Мои группы · {len(rows)-pending}    Приглашения · {pending}"
                           if rows else "Группы не найдены." if query else "Пока нет групп.")
        rows.sort(key=lambda g: not g.pending)
        layout = tuple((g.actor, g.room, g.title, g.pending) for g in rows)
        if s._group_layout == layout:
            for detail, group in zip(s._group_details, rows):
                update_widget(detail, text=self.description(group))
            return
        s._clear()
        s._group_layout = layout
        for group in rows:
            tile = ctk.CTkFrame(s.list, fg_color=BG, corner_radius=12)
            tile.pack(fill="x", pady=4)
            button(tile, "Отклонить" if group.pending else "Выйти",
                   lambda room=group.room: self._act(room, self.leave), outline=True, width=98).pack(side="right", padx=(0, 10))
            button(tile, "Принять" if group.pending else "Открыть",
                   lambda room=group.room: self._act(room, self.open), primary=group.pending, width=98).pack(side="right", padx=(0, 10))
            label(tile, group.title, 16, True, wraplength=355, justify="left").pack(anchor="w", padx=14, pady=(10, 0))
            detail = label(tile, self.description(group), 13, color=MUTED)
            detail.pack(anchor="w", padx=14, pady=(0, 10))
            s._group_details.append(detail)
        button(s.list, "Создать группу", self.create, outline=True, width=150).pack(anchor="w", pady=8)

    @staticmethod
    def description(group):
        desc = f"Участники · {len(group.participants)}"
        if group.pending:
            desc = f"Приглашение от {group.inviter}" if group.inviter else "Приглашение в группу"
        return desc + (f" · Новые сообщения · {group.unread}" if group.unread else "")

    def _act(self, room, action):
        group = next((g for g in self.rows if g.room == room), None)
        if group is not None:
            action(group)

    def open(self, group):
        s = self.social
        if not s.account or group.actor != s.account.id or group not in self.rows:
            return
        if group.pending:
            self.refresh(group.accept)
        else:
            s.shell.chat.open_group(group)

    def leave(self, group):
        s = self.social
        prompt = "Отклонить приглашение" if group.pending else "Выйти из группы"
        if messagebox.askyesno("Группы", f"{prompt} «{group.title}»?", parent=s.app):
            if group in self.rows and not s.busy:
                # Silence this room immediately, even if leaving the chat takes time.
                voice = s.shell.chat.voice
                if voice.room == group.room:
                    voice.unavailable(group.room)
                self.refresh(group.leave)

    def create(self):
        s = self.social
        account = s.account
        if not account or not s.snapshot or s.busy:
            return
        friends = {p.account.username.casefold(): p for p in s.snapshot[0]}
        if not friends:
            s.status.configure(text="Сначала добавьте друзей.")
            return
        title = simpledialog.askstring("Создать группу", "Название группы", parent=s.app)
        if not title or account is not s.account:
            return
        names = simpledialog.askstring("Пригласить друзей", "Никнеймы друзей через запятую", parent=s.app)
        if not names or account is not s.account:
            return
        try:
            people = [friends[name.strip().casefold()] for name in names.split(",")]
        except KeyError:
            s.status.configure(text="Проверьте никнеймы друзей.")
            return
        s.search.delete(0, "end")
        self.refresh(lambda client: native_groups.create(client, title, people))
