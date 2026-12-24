"""Account pages owned by the desktop launcher."""
from datetime import date

from tkinter import messagebox
import native_quests
import native_services as api
from desktop_shell import ctk, label, button, card, icon, SOFT, MUTED, ACTION, LINE

def header(parent,title,hint,action,cmd,glyph):
    top=ctk.CTkFrame(parent,fg_color=SOFT,corner_radius=16)
    top.pack(fill="x",pady=(0,14))
    label(top,"",image=icon(glyph,42)).pack(side="left",padx=(20,15),pady=20)
    button(top,action,cmd,primary=True,width=152).pack(side="right",padx=20)
    group=ctk.CTkFrame(top,fg_color="transparent")
    group.pack(side="left",fill="x",expand=True,pady=16)
    label(group,title,22,True).pack(anchor="w")
    label(group,hint,14,color=MUTED).pack(anchor="w",pady=(4,0))

def row(parent,title,desc,symbol,action="",cmd=None,progress=None):
    tile=card(parent)
    tile.pack(fill="x",pady=(0,9))
    label(tile,"",image=icon(symbol,27)).pack(side="left",padx=(18,14))
    if cmd:
        button(tile,action,cmd,outline=True,width=135).pack(side="right",padx=16)
    else:
        label(tile,action,15,True,ACTION).pack(side="right",padx=20)
    text=ctk.CTkFrame(tile,fg_color="transparent")
    text.pack(side="left",fill="x",expand=True,pady=13)
    label(text,title,16,True,wraplength=390,justify="left").pack(anchor="w")
    label(text,desc,14,color=MUTED,wraplength=390,justify="left").pack(anchor="w",pady=(3,0))
    if progress is not None:
        bar=ctk.CTkProgressBar(text,width=245,height=6,progress_color=ACTION,fg_color=LINE)
        bar.set(progress)
        bar.pack(anchor="w",pady=(8,0))

TITLES = {"profile": "Мой профиль", "achievements": "Достижения", "notifications": "Уведомления"}
EVENTS = {"request": ("Заявка в друзья", "friends"), "accepted": ("Заявка принята", "check"),
          "message": ("Новое сообщение", "bell"), "group": ("Сообщение группы", "friends"),
          "server": ("Событие сервера", "bell"), "mention": ("Упоминание", "bell"),
          "monitoring": ("Статус сервера", "chart"), "match": ("Знакомства", "friends")}


def total(rows):
    return f"{sum(bool(r['earned']) for r in rows)} из {len(rows)} получено"


def count(n):
    word = "непрочитанное" if n % 10 == 1 and n % 100 != 11 else "непрочитанных"
    return f"{n} {word}"


class AccountPages:
    def __init__(self, shell):
        self.shell = shell
        self.app = shell.app
        self.social = shell.social
        self.generation = 0
        # CTkScrollableFrame installs application-wide wheel handlers. Keep one
        # viewport for this launcher, and remove all account content on exit.
        self.page = ctk.CTkFrame(self.app.content, fg_color="transparent")
        self.top = ctk.CTkFrame(self.page, fg_color="transparent", height=1)
        self.top.pack(fill="x")
        self.body = ctk.CTkScrollableFrame(self.page, fg_color="transparent", corner_radius=0)
        self.body.pack(fill="both", expand=True)

    def clear(self):
        self.generation += 1
        for key in TITLES:
            self.app._page_frames.pop(key, None)
        self.page.pack_forget()
        for parent in (self.top, self.body):
            for widget in parent.winfo_children():
                widget.destroy()
        self.body._parent_canvas.yview_moveto(0)

    def open(self, key, **options):
        social = self.social
        account = social.account
        if not account:
            social.account_action(after_login=lambda: self.open(key))
            return
        self.clear()
        generation = self.generation
        page = self.top
        self.app._page_frames[key] = self.page
        self.app.show_tab(key)
        loading = label(page, "Загружаем данные Sparky ID…", color=MUTED)
        loading.pack(pady=32)

        def active():
            return (self.generation == generation and social.account is account
                    and self.shell.current == key and not self.app._closing)

        period = options.get("period") if key == "achievements" else None

        def error(message):
            if active():
                loading.configure(text=message)
                if key == "achievements":
                    self.period_tabs(page, period)
                button(page, "Обновить", lambda: self.open(key, period=period) if period
                       else self.open(key), outline=True).pack()

        def display(data):
            if not active():
                return
            loading.destroy()
            if key == "profile":
                self.profile(page, account, data)
            elif period:
                self.tasks(page, data, active)
            elif key == "achievements":
                self.awards(page, data)
            else:
                self.notifications(page, data, options)

        def start():
            if not active():
                return
            if social.busy:
                self.app.after(100, start)
                return
            task = {"profile": api.profile, "achievements": api.achievements,
                    "notifications": lambda client: api.notices(client, **options)}[key]
            if period:
                def task(client):
                    if options.get("claim"):
                        plan, slot = options["claim"]
                        plan.claim(client, slot)
                    if options.get("swap"):
                        plan, slot = options["swap"]
                        return plan.swap(client, slot)
                    return native_quests.load(client, period)
            social._run(task, display, error)

        start()

    def friends(self, view="friends"):
        if self.social.busy:
            generation = self.generation
            def retry():
                if self.generation == generation and self.shell.current in TITLES:
                    self.friends(view)
            self.app.after(100, retry)
            return
        self.social.select(view)
        self.app.show_tab("friends")

    def profile(self, page, account, data):
        from desktop_friends import PRESENCE
        friends, awards, unread, balance = data
        header(page, account.username, f"Sparky ID · {account.id}", "Выйти на устройстве",
               self.social.sign_out, "profile")
        unavailable = "Данные временно недоступны"
        description = unavailable
        if friends is not None:
            online = sum(p.presence in PRESENCE for p in friends)
            description = f"Всего друзей · {len(friends)}     В сети · {online}"
        body = self.body
        row(body, "Друзья", description, "friends", "Открыть", self.friends)
        row(body, "Достижения", total(awards) if awards is not None else unavailable,
            "adventures", "Мой прогресс", lambda: self.open("achievements"))
        row(body, "Уведомления", count(unread) if unread is not None else unavailable,
            "bell", "Посмотреть", lambda: self.open("notifications"))
        row(body, "Спарки", "Баланс аккаунта", "brand", balance.removeprefix("Ваш баланс · "))

    def period_tabs(self, page, period=None):
        tabs = ctk.CTkFrame(page, fg_color="transparent")
        tabs.pack(fill="x", pady=(0, 12))
        for value, title in ((None, "Достижения"), ("daily", "День"),
                             ("weekly", "Неделя"), ("monthly", "Месяц")):
            selected = period == value
            button(tabs, title, lambda p=value: self.open("achievements", period=p), width=116,
                   fg_color=SOFT if selected else "transparent",
                   **({"text_color": ACTION} if selected else {})).pack(side="left", padx=(0, 5))

    def tasks(self, page, plan, active):
        period = plan.period
        done = sum(q.ready or q.claimed for q in plan.quests)
        when = {"daily": "Сегодня", "weekly": "За неделю", "monthly": "За месяц"}[period]
        hint = f"{when} выполнено {done} из {len(plan.quests)}"
        if plan.can_swap:
            hint += " · Одна бесплатная замена"
        header(page, "Задания", hint, "Обновить",
               lambda: self.open("achievements", period=period), "adventures")
        self.period_tabs(page, period)

        def apply(slot, action):
            if not active():
                return
            if action == "swap" and not messagebox.askyesno(
                    "Заменить задание?", "Сегодня другой бесплатной замены не будет.", parent=self.app):
                return
            if active():
                self.open("achievements", period=period, **{action: (plan, slot)})

        for i, q in enumerate(plan.quests):
            title = "Получено" if q.claimed else "В процессе"
            command = None
            if q.ready:
                title, command = "Получить XP", lambda slot=i: apply(slot, "claim")
            elif plan.can_swap and not q.claimed:
                title, command = "Заменить", lambda slot=i: apply(slot, "swap")
            row(self.body, q.title, f"{q.current} из {q.target} · {q.xp} XP",
                "check" if q.claimed else "adventures", title, command, q.current / q.target)

    def awards(self, page, rows):
        xp = sum(r["xp"] for r in rows if r["earned"])
        header(page, total(rows), f"За выполненные условия начислено {xp} XP",
               "Обновить", lambda: self.open("achievements"), "adventures")
        self.period_tabs(page)
        body = self.body
        for r in rows:
            desc = f"{r['description']} · {r['current']} из {r['target']}"
            if r["earned"]:
                desc = "Получено " + date.fromisoformat(r["earned"]).strftime("%d.%m.%Y")
            elif r["adjusted"]:
                desc = "Начисление отменено · " + desc
            glyph = "friends" if "friend" in r["id"] else "check" if r["earned"] else "adventures"
            row(body, r["label"], desc, glyph, ("+" if r["earned"] else "") + str(r["xp"]) + " XP",
                progress=r["current"] / r["target"])

    def notifications(self, page, data, options):
        unread, rows, cursor = data
        self.shell.bell.configure(text=("99+" if unread > 99 else str(unread)) if unread else "")
        def feed(**params):
            self.open("notifications", **params)
        header(page, count(unread), "События твоего Sparky ID", "Прочитать все" if unread else "Обновить",
               (lambda: feed(mark="all")) if unread else feed, "bell")
        body = self.body
        if not rows:
            label(body, "Уведомлений пока нет.", color=MUTED).pack(pady=20)
        for key, kind, desc, read in rows:
            title, glyph = EVENTS.get(kind, ("Уведомление", "bell"))
            if kind == "request":
                row(body, title, desc, glyph, "К заявкам", lambda: self.friends("incoming"))
            else:
                row(body, title, desc, glyph, "Прочитано", None if read else lambda k=key: feed(mark=k))
        if cursor:
            button(body, "Следующие", lambda: feed(before=cursor), outline=True).pack(pady=6)
        if options.get("before"):
            button(body, "К последним", feed, outline=True).pack(pady=6)
