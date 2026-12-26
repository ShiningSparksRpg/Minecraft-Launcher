"""Sparky ID secret discoveries. Only the server can advance a journey."""
import time
from tkinter import messagebox

import customtkinter as ctk

from desktop_shell import BG, MUTED, SOFT, card, button, label
from sparky_identity import ProjectError
from secret_scene import render

PATH = "/api/project/cosmetics/atlas/step"
ROOMS = dict(home="Главная", catalog="Серверы", profile="Профиль", market="Маркет",
             forum="Форум", garden="Сад", launcher="Лаунчер", inventory="Инвентарь",
             library="Библиотека", atelier="Гардероб", harbour="Причал", chat="Sparky AI")
POSES = dict(idle="На месте", run="Бег", jump="Прыжок", glide="Полёт")
RANKS = dict(common="Обычные", uncommon="Необычные", rare="Редкие", epic="Эпические")


def request(client, owner, revision, action="sync", value=None):
    if not client.account or client.account.id != owner:
        raise ProjectError("Профиль изменился. Откройте атлас заново.")
    body = {"action": action}
    if value is not None:
        body["value"] = value
    if action != "sync":
        body["revision"] = revision
    reply = client._request("POST", PATH, json=body,headers={"X-Sparky-Atlas-Owner":owner})
    state = reply.get("data")
    if (reply.get("account") != owner or not isinstance(state, dict)
            or state.get("visit") not in ROOMS or state.get("pose") not in POSES
            or type(state.get("revision")) is not int or len(state.get("items", ())) != 20
            or state.get("wear") not in state.get("inventory", []) + state.get("gifts", [])):
        raise ProjectError("Не удалось проверить прогресс Sparky ID.")
    return state


def open_atlas(app, parent):
    social = app.desktop.social
    if not social or not social.account:
        messagebox.showinfo("Тайны", "Войдите в Sparky ID и откройте «Тайны» ещё раз.", parent=parent)
        return
    old = getattr(app, "secret_window", None)
    if old and old.winfo_exists():
        old.deiconify()
        old.lift()
        return
    app.secret_window = Atlas(parent, social)


class Atlas(ctk.CTkToplevel):
    def __init__(self, parent, social):
        super().__init__(parent)
        self.social, self.owner, self.session = social, social.account.id, social.client
        self.state_data = {}
        self.pending = False
        self.timer = None
        self.configure(fg_color=BG)
        self.title("Sparky · Атлас тайн")
        self.geometry("790x550")
        self.minsize(720,500)
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x",padx=20,pady=16)
        label(top,"Атлас тайн",23,True).pack(side="left")
        self.retry = button(top,"Обновить",lambda:self.act("sync"),outline=True)
        self.message = label(top,"",13,False,MUTED,wraplength=390)
        self.message.pack(side="left",padx=14)
        right = card(self,width=278)
        right.pack(side="right",fill="y",padx=(0,18),pady=(0,18))
        right.pack_propagate(False)
        self.score = label(right,"Секретные вещи",16,True)
        self.score.pack(anchor="w",padx=16,pady=14)
        self.items = ctk.CTkScrollableFrame(right,fg_color="transparent")
        self.items.pack(fill="both",expand=True,padx=6,pady=(0,8))
        left = card(self)
        left.pack(fill="both",expand=True,padx=18,pady=(0,18))
        self.rooms = self.menu(left,ROOMS,lambda k:self.act("visit",k))
        self.scene = ctk.CTkScrollableFrame(left,fg_color="transparent")
        self.scene.pack(fill="both",expand=True,padx=8,pady=(0,12))
        self.after(150,self.lift)
        self.after(80,lambda:self.act("sync"))
        self.watch()

    def watch(self):
        if not self.current():
            self.destroy()
            return
        self.after(400,self.watch)

    def current(self):
        return (self.winfo_exists() and self.session is self.social.client and self.social.account
                and self.social.account.id == self.owner)

    def destroy(self):
        if self.timer:
            self.after_cancel(self.timer)
            self.timer = None
        super().destroy()

    @staticmethod
    def menu(parent, choices, choose):
        keys = {v:k for k,v in choices.items()}
        widget = ctk.CTkOptionMenu(parent,values=list(keys),height=36,
            fg_color=("#176ba5","#245073"),button_color=("#155683","#2c638c"),
            command=lambda text:choose(keys[text]))
        widget.pack(fill="x",padx=16,pady=16)
        return widget

    def act(self, action, value=None):
        if self.pending or not self.current():
            return
        self.pending = True
        old = self.state_data
        def fail(reason):
            self.pending = False
            if self.current():
                self.rooms.set(ROOMS[old.get("visit","home")])
                self.message.configure(text=reason)
                self.retry.pack(side="right")
        def done(s):
            self.pending = False
            if not self.current():
                return
            self.retry.pack_forget()
            self.state_data = s
            self.rooms.set(ROOMS[s["visit"]])
            text = ""
            if s["added"]:
                text = "Получено · " + ", ".join(name for k,name in s["items"] if k in s["added"])
            elif action == "mate" and old["chess"] == s["chess"]:
                text = "Король ушёл от мата. Попробуй ещё раз."
            elif action == "phrase":
                text = "Проверь порядок фрагментов."
            elif action == "salvo":
                text = "Готово. Ждём других участников."
            self.message.configure(text=text)
            self.draw(s)
        def start():
            if not self.current():
                return
            if self.social.busy:
                self.after(160,start)
                return
            self.social._run(lambda c:request(c,self.owner,old.get("revision"),action,value),done,fail)
        start()

    def note(self,text,heading=False):
        label(self.scene,text,17 if heading else 14,heading,wraplength=330,
              justify="left").pack(anchor="w",padx=8,pady=(11 if heading else 4,4))

    def cmd(self,text,action,value=None,parent=None):
        b = button(parent or self.scene,text,lambda:self.act(action,value),outline=True,width=46 if parent else 164)
        b.pack(side="left" if parent else "top",anchor="w",padx=2 if parent else 8,pady=6)
        return b

    def row(self):
        row = ctk.CTkFrame(self.scene,fg_color="transparent")
        row.pack(anchor="w",padx=6)
        return row

    def draw(self,s):
        if self.timer:
            self.after_cancel(self.timer)
            self.timer = None
        for child in self.scene.winfo_children():
            child.destroy()
        if getattr(self,"previous_room",None) != s["visit"]:
            self.scene._parent_canvas.yview_moveto(0)
            self.previous_room = s["visit"]
        owned = set(s["inventory"])
        if getattr(self,"shown",None) != owned:
            self.score.configure(text=f"Секретные вещи  ·  {len(owned)} / 20")
            for child in self.items.winfo_children():
                child.destroy()
            for k,name in s["items"]:
                label(self.items,("✓  " if k in owned else "    ")+name,14,k in owned).pack(anchor="w",padx=5,pady=6)
            if "keeper" in s["gifts"]:
                label(self.items,"Хранитель тайн · костюм и Sparky-чародей в гардеробе",14,True,
                      wraplength=198,justify="left").pack(anchor="w",padx=5,pady=8)
            self.shown = owned
        v = s["visit"]
        note,cmd = self.note,self.cmd
        if v == "home":
            note(f'{s["weatherNow"]} · замечено {len(s["weather"])}/4',True)
            note("По Москве роса с 6 до 11, дождь до 16, радуга до 21. Затем появляется дымка.")
            cmd("Запомнить погоду","observe")
            cmd("Обновить","sync")
            if s["canRain"] and "boot89" not in owned:
                if not s["rain"]:
                    cmd("Поймать лягушку","frog")
                else:
                    b = cmd(f'Поймать каплю · {s["drops"]}/30',"drop",s["rain"]["id"])
                    b.configure(state="disabled")
                    b.after(190,lambda:b.configure(state="normal"))
        elif v == "catalog":
            note("Батискаф",True)
            if s.get("bubble"):
                bubble = s["bubble"]
                note("Повтори узор · "+"  ".join(bubble["pattern"])+f' · {bubble["next"]}/4')
                row = self.row()
                for sign in s["syllables"]:
                    cmd(sign,"dive",sign,row)
            cmd("Другой узор" if s.get("bubble") else "Пузырёк","bubble")
        elif v == "profile":
            note(f'Следы ягуара · {len(s["tracks"])}/5. Собери по одному в пяти разделах.')
        elif v == "market":
            note("У прилавка с саженцами притаился фрагмент грибницы.")
        elif v == "forum":
            note(f'За полезные публикации тебя поблагодарили {s["thanks"]} из 10 разных игроков.')
            note(f'Подтверждённые полезные темы с пометкой «[Гайд]» · {s["guides"]}/5')
        elif v == "launcher":
            note("Ночной экспресс",True)
            note("Включи тёмную тему перрона в первые пять минут каждого часа.")
            cmd("Светлая тема" if s.get("dark") else "Тёмная тема","theme",not s.get("dark"))
            if s["train"]:
                cmd("Сесть в поезд","train")
            else:
                cmd("Проверить перрон","sync")
        elif v == "garden":
            note("Святилище сакуры",True)
            note(f'Дней полива · {len(s["water"])} из 14')
            if not s.get("planted"):
                cmd("Посадить сакуру","plant")
            elif not s["watered"] and "crown89" not in owned:
                cmd("Полить","water")
            else:
                note("Сегодня полито" if s["watered"] else "Сакура выросла")
            note("Сад под стеклом",True)
            note(f'Споры из профиля, Маркета и Форума · {len(s["spores"])}/3')
            if len(s["spores"]) == 3 and "chest89" not in owned:
                cmd("Вырастить гриб","mushroom")
        elif v == "inventory":
            note(f'Все три ежедневных задания · {s["streak"]}/7 дней подряд.')
            note("Забери по 10 доступных вещей каждой редкости.")
            for i,(rank,title) in enumerate(RANKS.items()):
                cmd(f'{title} · {s["bag"][i]}/10',"collect",rank)
            note(f'Уровень · {s["level"]}/100')
            if s["level"] >= 100:
                cmd("Скважина","key")
        elif v == "library":
            self.library(s)
        elif v == "atelier":
            self.wardrobe(s)
        elif v == "harbour":
            note(f'Левиафан · {s["raid"]["hp"]}/12',True)
            note("Атакуйте по очереди. На бой отведено две минуты.")
            if s["raid"]["wait"]:
                cmd("Ход напарника · проверить","sync")
            else:
                cmd("Нанести удар","raid")
            note("Бортовой залп",True)
            note("Зайдите в общую голосовую комнату вшестером с друзьями. У всех есть 30 секунд на «Готов».")
            cmd("Готов","salvo")
            cmd("Обновить","sync")
        elif v == "chat":
            note(f'Секретная фраза · {len(s["pages"])}/5',True)
            note("Проверяется только здесь, без отправки в чат.")
            note("   ".join(f"{i+1} · {part}" for i,part in s["shards"]))
            if len(s["pages"]) == 5:
                entry = ctk.CTkEntry(self.scene,placeholder_text="Расшифруй послание")
                entry.pack(fill="x",padx=8,pady=6)
                button(self.scene,"Проверить",lambda:self.act("phrase",entry.get()[:95]),outline=True).pack(anchor="w",padx=8)
        if v in ("home","catalog","profile","market","forum"):
            note("Находки",True)
            if v not in s["tracks"]:
                cmd("След ягуара","track")
            if v not in s["pages"]:
                cmd("Фрагмент","fragment")
            if v in ("profile","market","forum") and v not in s["spores"]:
                cmd("Спора","spore")

    def library(self,s):
        note,cmd = self.note,self.cmd
        note(f'Собор света · {s["badges"]}/25 достижений вместе с тайнами',True)
        if s.get("glyph"):
            note(f'Найди осколок {s["glyph"]} · {len(s["glass"])}/25')
            for i,sign in enumerate(s["glyphs"]):
                if i%5 == 0:
                    row = self.row()
                b = cmd(sign,"glass",sign,row)
                if sign in s["glass"]:
                    b.configure(state="disabled")
        if s["chess"] == 5:
            note("Пять матов из пяти")
        elif not s.get("board"):
            cmd("Открыть старый том","board")
        else:
            note(f'Мат в один ход · {s["chess"]+1}/5. Выбери поле для белого ферзя.')
            marks = dict(zip(s["board"],"♚♔♕"))
            grid = self.row()
            for y in range(8):
                for x in range(8):
                    square = "abcdefgh"[x]+str(8-y)
                    button(grid,marks.get(square,""),lambda c=square:self.act("mate",c),
                           width=35,height=35,border_spacing=0,corner_radius=2,
                           state="disabled" if square in marks else "normal",
                           fg_color=SOFT if (x+y)%2 else BG).grid(row=y,column=x)

    def wardrobe(self,s):
        choices = {k:title for k,title in s["items"] if k in s["inventory"]}
        if "keeper" in s["gifts"]:
            choices["keeper"] = "Хранитель Sparky"
        key = s["wear"]
        self.menu(self.scene,choices,lambda k:self.act("wear",k)).set(choices[key])
        pic = ctk.CTkLabel(self.scene,text="")
        pic.pack()
        start = time.monotonic()
        def paint():
            if not self.current() or not pic.winfo_exists():
                return
            index = int((time.monotonic()-start)*24)
            im = render(key,s.get("original",False),s["pose"],s["degrees"],index)
            pic.configure(image=ctk.CTkImage(light_image=im,dark_image=im,size=(226,226)))
            self.timer = self.after(54 if self.winfo_viewable() else 400,paint)
        paint()
        if key == "keeper":
            original = s.get("original",False)
            self.cmd("Показать эволюцию" if original else "Вернуть обычную форму","evolve",original)
        row = self.row()
        for pose,title in POSES.items():
            self.cmd(title,"pose",pose,row)
        if s["pose"] == "glide":
            row = self.row()
            self.cmd("↶ 30°","rotate",-30,row)
            self.cmd("↷ 30°","rotate",30,row)
            if s["stars"] < 3 and abs(s["degrees"]) >= 120*(1+s["stars"]):
                self.cmd("Зажечь","star",s["stars"],row)
            self.note(f'{abs(s["degrees"])}° · {s["stars"]}/3')
        self.note("В полёте сделай круг и зажги звёзды на 120°, 240° и 360°.")
        self.note(f'Танец вееров · {s["combo"]}/7',True)
        self.note(" → ".join(POSES[k] for k in s["dance"]))
