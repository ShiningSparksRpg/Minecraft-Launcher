"""Native voice controls shared between the sidebar and the writable direct chat."""
from importlib.util import find_spec
from time import monotonic

from desktop_shell import button, card, label, ctk, SOFT, MUTED, update_widget
from direct_call import DirectCall
from group_call import GroupCall
from voice_inbox import read_inbox
from native_voice import Invitation, Voice
from sparky_identity import ProjectError


def available(client):
    if any(find_spec(name) is None for name in ("aiortc", "av", "sounddevice")):
        return False
    client._require_account()
    flags = client._request("GET", "/api/project/chats").get("features")
    enabled = isinstance(flags, dict) and flags.get("voice") is True
    client.voice_rooms = enabled and flags.get("voiceRooms") is True
    return enabled


class VoicePanel:
    def __init__(self, chat):
        self.chat, self.app, self.social = chat, chat.app, chat.social
        self.generation = 0
        self.visible = None
        self.listening = False
        self.name = ""
        self.room = self.call = self.line = self.invite = self.timer = None
        self.mode = ""

    def cancel_timer(self):
        if self.timer is not None:
            self.app.after_cancel(self.timer)
            self.timer = None

    def later(self, delay, action):
        self.cancel_timer()
        generation = self.generation

        def guarded():
            self.timer = None
            if generation == self.generation and self.listening and not self.app._closing:
                action()

        self.timer = self.app.after(delay, guarded)

    def close(self):
        self.listening = False
        self.visible = None
        self.name = ""
        self.generation += 1
        self.cancel_timer()
        if self.call:
            self.call.hang_up()
        if self.line:
            self.line.destroy()
        self.room = self.call = self.line = self.invite = None
        self.mode = ""

    def listen(self):
        if self.listening or not self.social.account:
            return
        self.listening = True
        self.voice = Voice()
        self.request(available, self.enabled)

    def attach(self):
        if self.mode:
            self.draw(self.mode, force=True)
            if self.mode == "connected":
                self.tick()

    def activate(self, room):
        if room == self.visible:
            return
        self.visible = room
        if not self.call and not self.invite:
            self.room = room
        if not self.listening:
            self.listen()
        else:
            self.attach()

    def detach(self):
        self.visible = None
        if not self.call and not self.invite:
            self.room = None
        self.attach()

    def unavailable(self, room):
        if room == self.room:
            self.close()
            self.listen()
        elif self.visible == room:
            self.detach()

    def request(self, task, success):
        if not self.listening:
            return
        if self.social.busy:
            self.later(200, lambda: self.request(task, success))
            return
        generation = self.generation

        def deliver(value):
            if self.generation == generation:
                success(value)

        def failed():
            if self.generation == generation:
                visible = self.visible
                self.close()
                self.visible = self.room = visible
                self.listening = True
                self.voice = Voice()
                self.later(12000, lambda: self.request(available, self.enabled))

        def expired():
            if self.generation == generation:
                self.changed("expired")

        read_inbox(self.social, task, deliver, failed, expired)

    def enabled(self, value):
        self.social.rooms.enabled(bool(value and getattr(self.social.client, "voice_rooms", False)))
        if value:
            self.poll()
        else:
            self.later(60000, lambda: self.request(available, self.enabled))

    def poll(self):
        if self.social.rooms.call:
            self.later(2500, self.poll)
        elif not self.call:
            self.request(self.voice.invitation, self.incoming)

    def incoming(self, value):
        if self.social.rooms.call:
            self.later(2500, self.poll)
            return
        old = self.invite
        self.invite = value if isinstance(value, Invitation) else None
        self.room = self.invite.room if self.invite else self.visible
        if self.invite:
            self.name = self.invite.group or self.invite.caller
        self.draw("incoming" if self.invite else "idle", force=old != self.invite)
        self.later(3000, self.poll)

    def mic_text(self):
        muted = self.call and self.call.muted.is_set()
        if self.visible != self.room:
            return "Вкл. микрофон" if muted else "Выкл. микрофон"
        return "Включить микрофон" if muted else "Выключить микрофон"

    def group_call(self):
        if self.call:
            return isinstance(self.call, GroupCall)
        return bool(self.invite.group if self.invite else self.chat.group)

    def dock(self, title):
        tile = self.line = ctk.CTkFrame(self.app.sidebar, fg_color=SOFT, corner_radius=13)
        tile.pack(side="bottom", fill="x", padx=12, pady=12)
        name = self.name if len(self.name) <= 14 else self.name[:13] + "…"
        label(tile, name, 16, True).pack(anchor="w", padx=12, pady=(10, 1))
        self.title = label(tile, title, 13, color=MUTED)
        self.title.pack(anchor="w", padx=12, pady=(0, 8))
        if self.mode in ("ended", "failed", "ending"):
            return
        incoming = self.mode == "incoming"
        if incoming or self.mode == "connected":
            self.primary = button(tile, "Принять" if incoming else self.mic_text(),
                                  self.begin if incoming else self.toggle, width=140, height=31, primary=True)
            self.primary.pack(fill="x", padx=10)
        end_text = "Выйти из звонка" if self.group_call() else "Завершить"
        self.secondary = button(tile, "Отклонить" if incoming else end_text,
                                self.decline if incoming else self.end, width=140, height=31, outline=True)
        self.secondary.pack(fill="x", padx=10, pady=(5, 10))

    def draw(self, mode, force=False):
        if self.mode == mode and not force:
            return
        self.mode = mode
        if self.line:
            self.line.destroy()
            self.line = None
        if not self.room:
            return
        title = {"idle": "Голосовой звонок", "incoming": "Входящий звонок",
                 "connecting": "Подключение…", "ringing": "Вызываем…",
                 "connected": "Разговор · 00:00", "ending": "Завершение…",
                 "failed": "Не удалось подключиться", "ended": "Звонок завершён"}[mode]
        if self.group_call():
            if mode == "idle":
                title = "Групповой звонок"
            elif mode == "incoming":
                title = "Звонок группы"
        if self.visible != self.room:
            if mode != "idle":
                self.dock(title)
            return
        self.line = card(self.chat.top)
        self.line.pack(fill="x", pady=(0, 12))
        self.title = label(self.line, title, 16, True)
        self.title.pack(side="left", padx=18, pady=16)
        if mode in ("failed", "ended", "ending"):
            return
        if mode != "idle":
            decline = mode == "incoming"
            end_text = "Выйти из звонка" if self.group_call() else "Завершить"
            self.secondary = button(self.line, "Отклонить" if decline else end_text,
                                    self.decline if decline else self.end, outline=True, width=145 if self.group_call() else 120)
            self.secondary.pack(side="right", padx=(0, 14))
        if mode in ("ringing", "connecting"):
            return
        active = mode == "connected"
        text = self.mic_text() if active else "Принять" if self.invite else "Позвонить"
        self.primary = button(self.line, text, self.toggle if active else self.begin,
                              primary=not active, outline=active, width=190 if active else 120)
        self.primary.pack(side="right", padx=14)

    def decline(self):
        invite = self.invite
        if not invite or self.call:
            return
        self.cancel_timer()
        self.generation += 1
        self.draw("ending")
        voice = self.voice
        self.request(lambda client: voice.decline(client, invite), lambda _: self.incoming(None))

    def begin(self):
        if self.social.rooms.call:
            return
        if not self.room or self.call or self.mode not in ("idle", "incoming") or not self.social.account:
            return
        self.cancel_timer()
        self.generation += 1
        generation = self.generation
        if not self.invite:
            self.name = self.chat.group.title if self.chat.group else self.chat.peer_name
        self.draw("connecting")

        def notify(state):
            def deliver():
                if self.generation == generation:
                    self.changed(state)
            self.app.dispatch_ui(deliver)

        try:
            driver = GroupCall if self.group_call() else DirectCall
            self.call = driver(self.social.client, self.social.session_lock,
                                   self.social.cancel, self.room, notify)
            self.call.start(self.invite)
        except (ProjectError, RuntimeError):
            self.changed("failed")

    def changed(self, state):
        if state in ("ended", "failed", "expired"):
            self.call = self.invite = None
            if state == "expired":
                self.close()
                self.chat.shell.close_pages()
                self.app.show_tab("friends")
                self.social._guest("Сеанс завершён. Войдите в Sparky ID ещё раз.")
                return
            self.draw(state)
            self.later(2200, self.poll)
        elif self.call and self.mode != "ending":
            if self.mode == state:
                return
            self.draw(state)
            if state == "connected":
                self.started = monotonic()
                self.tick()

    def tick(self):
        if self.mode == "connected":
            minutes, seconds = divmod(int(monotonic() - self.started), 60)
            title = f"В разговоре · {self.call.count}" if self.group_call() else f"Разговор · {minutes:02}:{seconds:02}"
            update_widget(self.title, text=title)
            self.later(500, self.tick)

    def toggle(self):
        if self.call and self.mode == "connected":
            muted = not self.call.muted.is_set()
            self.call.mute(muted)
            self.primary.configure(text=self.mic_text())

    def end(self):
        if self.call:
            self.cancel_timer()
            self.call.hang_up()
            self.draw("ending")
