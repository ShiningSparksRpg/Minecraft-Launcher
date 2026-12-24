"""Private desktop conversations, sharing the authenticated social worker."""
from tkinter import messagebox

import customtkinter as ctk

import native_chat as api
from desktop_account import header
from desktop_voice import VoicePanel
from desktop_shell import ACTION, BG, INK, MUTED, PANEL, SOFT, button, card, font, label, update_widget
from sparky_identity import ProjectError


class DirectMessages:
    def __init__(self, shell):
        self.shell, self.app, self.social = shell, shell.app, shell.social
        self.generation = 0
        self.group = None
        self.active = False
        self._follow_sent = False
        self.bubbles, self.older = {}, None
        self.rows = self.room = self.pending = None
        self.page = ctk.CTkFrame(self.app.content, fg_color="transparent")
        self.top = ctk.CTkFrame(self.page, fg_color="transparent")
        self.top.pack(fill="x")
        bottom = card(self.page)
        bottom.pack(side="bottom", fill="x", pady=(12, 0))
        self.send = button(bottom, "Отправить", self.submit, primary=True, width=130)
        self.send.pack(side="right", padx=14, pady=12)
        self.entry = ctk.CTkEntry(bottom, fg_color=BG, text_color=INK, font=font(15),
                                  height=40, border_width=0, placeholder_text="Написать сообщение…")
        self.entry.pack(side="left", fill="x", expand=True, padx=(14, 0))
        self.entry.bind("<Return>", lambda event: self.submit())
        self.status = label(self.page, "", 13, color=MUTED)
        self.status.pack(side="bottom", fill="x")
        self.body = ctk.CTkScrollableFrame(self.page, fg_color="transparent", corner_radius=0)
        self.body.pack(fill="both", expand=True)
        self.canvas = self.body._parent_canvas
        self.voice = VoicePanel(self)

    def close(self):
        self.voice.detach()
        self.group = None
        self.generation += 1
        self.active = False
        self._follow_sent = False
        self.app._page_frames.pop("messages", None)
        self.page.pack_forget()
        for parent in (self.top, self.body):
            for widget in parent.winfo_children():
                widget.destroy()
        self.entry.configure(state="normal")
        self.entry.delete(0, "end")
        self.status.configure(text="")
        self.bubbles, self.older = {}, None
        self.room = self.pending = self.rows = self.before = self.seen = None
        self.sending = False

    def open_group(self, group):
        if not self.social.account or self.social.account.id != group.actor or group.pending:
            return
        self.close()
        self.active = True
        self.group, self.room = group, group.room
        self.app._page_frames["messages"] = self.page

        def back():
            self.app.show_tab("friends")
            self.social.refresh()

        title = group.title if len(group.title) <= 25 else group.title[:24] + "…"
        header(self.top, title, "Групповая переписка", "К группам", back, "friends")
        self.app.show_tab("messages")
        self.send.configure(state="disabled")
        self.fetch()

    def open(self, person):
        if not self.social.account or not self.social.snapshot or person not in self.social.snapshot[0]:
            return
        self.close()
        self.active = True
        self.app._page_frames["messages"] = self.page
        self.peer_name = person.account.username
        header(self.top, person.account.username, "Личная переписка", "К друзьям",
               self.shell.all_friends, "friends")
        self.app.show_tab("messages")
        self.send.configure(state="disabled")
        self.status.configure(text="Загрузка переписки…")
        self.entry.focus_set()

        def ready(result):
            room, state = result
            self.room = room
            if state == "pending":
                generation = self.generation
                agreed = messagebox.askyesno("Личная переписка",
                    f"Принять приглашение в чат от {person.account.username}?", parent=self.app)
                if generation != self.generation or not self.active:
                    return
                if not agreed:
                    self.shell.all_friends()
                    return
                self.run(lambda client: api.accept(client, room), lambda _: self.fetch(),
                         lambda error: self.status.configure(text=error))
            else:
                self.fetch()

        self.run(lambda client: client.conversation(person), ready,
                 lambda error: self.status.configure(text=error))

    def later(self, delay, callback):
        generation = self.generation

        def guarded():
            if self.active and generation == self.generation and not self.app._closing:
                callback()

        self.app.after(delay, guarded)

    def run(self, task, success, failure):
        if self.social.busy:
            self.later(120, lambda: self.run(task, success, failure))
            return
        generation = self.generation

        def deliver(fn, result):
            if self.active and self.generation == generation:
                fn(result)

        self.social._run(task, lambda value: deliver(success, value),
                         lambda error: deliver(failure, error))

    def fetch(self, before=None):
        room = self.room
        if not room or self.sending:
            return
        self.before = before
        # A manual page change or send supersedes earlier polls.
        self.generation += 1

        def ready(value):
            rows, cursor, writable = value
            if writable:
                self.voice.activate(room)
            else:
                self.voice.unavailable(room)
            update_widget(self.send, state="normal" if writable else "disabled")
            if not writable:
                update_widget(self.status, text="Пока нет других участников." if self.group else
                                      "Приглашение отправлено. Дождитесь ответа собеседника.")
            elif not self.pending:
                update_widget(self.status, text="")
            if self.rows != value:
                self.render(rows, cursor)
                self.rows = value
            if before is None:
                self.later(250, self.mark_visible)
            self.later(6000, self.poll)

        def failed(error):
            self.voice.unavailable(room)
            self.status.configure(text=error)
            self.send.configure(state="disabled")
            self.rows = None
            self.bubbles, self.older = {}, None
            for child in self.body.winfo_children():
                child.destroy()
            self.later(12000, self.poll)

        group = self.group
        self.run(lambda client: group.messages(client, before) if group else api.messages(client, room, before),
                 ready, failed)

    def poll(self):
        if self.app.state() == "iconic" or self.social.busy:
            self.later(1500, self.poll)
        else:
            self.fetch(self.before)

    def render(self, rows, cursor):
        position, end = self.canvas.yview()
        follow = self.rows is None or self._follow_sent or end >= 0.999
        self._follow_sent = False
        # At most 50 messages. Reuse unchanged bubbles on new, edited or deleted
        # messages, including the sliding window when the server advances its cursor.
        if self.rows is None or self.before or not rows or not self.rows[0]:
            for child in self.body.winfo_children():
                child.destroy()
            self.bubbles = {}
            self.older = None
        if self.older and not cursor:
            self.older.destroy()
            self.older = None
        if cursor and not self.older:
            self.older = button(self.body, "Предыдущие сообщения", self._previous, outline=True)
            self.older.pack(before=next(iter(self.bubbles.values()), None))
        if not rows:
            label(self.body, "Сообщений пока нет.", color=MUTED).pack(pady=18)
        previous = self.bubbles
        self.bubbles = {}
        last = self.older
        existing = list(previous)
        seen = {}
        for row in rows:
            mid, mine, author, text = row
            seen[mid] = seen.get(mid, 0) + 1
            key = row, seen[mid]
            if key in previous:
                bubble = previous.pop(key)
                if existing[0] != key:
                    bubble.pack_configure(after=last, before=None if last else next(iter(previous.values()), None))
                existing.remove(key)
                last = self.bubbles[key] = bubble
                continue
            bubble = ctk.CTkFrame(self.body, fg_color=SOFT if mine else PANEL, corner_radius=16)
            bubble.pack(anchor="e" if mine else "w", pady=6, after=last,
                        before=None if last else next(iter(previous.values()), None))
            last = self.bubbles[key] = bubble
            label(bubble, "Вы" if mine else author, 14, True, ACTION).pack(anchor="w", padx=16, pady=(10, 3))
            label(bubble, text, 15, wraplength=460, justify="left").pack(anchor="w", padx=16, pady=(0, 12))
        for bubble in previous.values():
            bubble.destroy()
        if self.before:
            button(self.body, "К последним", lambda: self.turn(None), outline=True).pack()
        self.later(60, lambda: self.canvas.yview_moveto(1 if follow else position))

    def _previous(self):
        if self.rows and self.rows[1]:
            self.turn(self.rows[1])

    def turn(self, cursor):
        if not self.sending:
            self.rows = None
            self.fetch(cursor)

    def mark_visible(self):
        if (not self.rows or not self.rows[0] or self.before or self.sending or self.social.busy
                or not self.page.winfo_viewable() or self.app.focus_displayof() is None
                or self.canvas.yview()[1] < 0.999):
            return
        last = self.rows[0][-1][0]
        if self.seen != last:
            room = self.room
            group = self.group
            self.run(lambda client: group.read_through(client, last) if group else api.read_through(client, room, last),
                     lambda _: setattr(self, "seen", last), lambda _: None)

    def submit(self):
        if not self.active or self.sending or not self.room or self.send.cget("state") == "disabled":
            return
        try:
            text = self.entry.get()
            if not self.pending or self.pending[1] != text.strip():
                self.pending = api.draft(text)
        except ProjectError as error:
            self.status.configure(text=str(error))
            return
        room, pending = self.room, self.pending
        self.generation += 1
        self.sending = True
        self.entry.configure(state="disabled")
        self.send.configure(state="disabled")
        self.status.configure(text="Отправка…")

        def finish(error=None):
            self.sending = False
            self.entry.configure(state="normal")
            self.send.configure(state="normal")
            if error:
                self.status.configure(text=error)
                self.fetch()
            else:
                self.entry.delete(0, "end")
                self.pending = None
                self._follow_sent = True
                if self.before:
                    self.rows = None
                self.status.configure(text="")
                self.fetch()
            self.entry.focus_set()

        group = self.group
        self.run(lambda client: group.send(client, pending) if group else api.send(client, room, pending),
                 lambda _: finish(), finish)
