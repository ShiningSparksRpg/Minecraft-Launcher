"""Opt-in local development UI for SparkyFriends."""
import json
from urllib.parse import urlencode
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.error import HTTPError
import customtkinter as ctk

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

class FriendsWindow(ctk.CTkToplevel):
    def __init__(self,parent,port=8765):
        super().__init__(parent,fg_color="#EAF6FF")
        self.title("SparkyFriends")
        self.geometry("760x640")
        self.token=None
        self.base_url=f"http://127.0.0.1:{port}"
        self.opener=build_opener(ProxyHandler({}),NoRedirect())
        ctk.CTkLabel(self,text="SparkyFriends",font=("Arial",30,"bold"),text_color="#24577D").pack(pady=(18,2))
        ctk.CTkLabel(self,text="Найди своих. Играй вместе. • Локальный тест",text_color="#477EA5").pack()
        self.status=ctk.CTkLabel(self,text="Войдите в отдельный тестовый аккаунт",text_color="#24577D",wraplength=680)
        self.status.pack(pady=8)
        self.body=ctk.CTkFrame(self,fg_color="#FFFFFF")
        self.body.pack(fill="both",expand=True,padx=20,pady=12)
        self.login_view()

    def api(self,path,data=None):
        headers={"Accept":"application/json"}
        if self.token:
            headers["Authorization"]="Bearer "+self.token
        if data is not None:
            headers["Content-Type"]="application/json"
        request=Request(self.base_url+path,data=None if data is None else json.dumps(data).encode(),headers=headers)
        with self.opener.open(request,timeout=2) as response:
            return json.loads(response.read(262144))

    def action(self,fn):
        try:
            fn()
        except HTTPError as exc:
            self.status.configure(text="Запрос отклонён ("+str(exc.code)+")")
        except Exception:
            self.status.configure(text="Локальный SparkyFriends API недоступен или запрос некорректен.")

    def clear(self):
        for child in self.body.winfo_children():
            child.destroy()

    def button(self,parent,text,command):
        return ctk.CTkButton(parent,text=text,fg_color="#377DAA",hover_color="#29658E",command=lambda:self.action(command))

    def login_view(self):
        self.clear()
        nick=ctk.CTkEntry(self.body,placeholder_text="Игровой никнейм",width=280)
        nick.pack(pady=(30,8))
        password=ctk.CTkEntry(self.body,placeholder_text="Отдельный тестовый пароль",show="*",width=280)
        password.pack(pady=8)
        def auth(register):
            data={"nick":nick.get(),"password":password.get()}
            try:
                if register:
                    self.api("/register",data)
                    self.status.configure(text="Аккаунт создан. Теперь войдите.")
                else:
                    self.token=self.api("/login",data)["token"]
                    self.dashboard()
            finally:
                if password.winfo_exists():
                    password.delete(0,"end")
        self.button(self.body,"Войти",lambda:auth(False)).pack(pady=6)
        self.button(self.body,"Регистрация",lambda:auth(True)).pack(pady=6)

    def dashboard(self):
        self.clear()
        self.status.configure(text="Локальный аккаунт • публичный поиск отключён")
        nav=ctk.CTkFrame(self.body,fg_color="#DCEFFC")
        nav.pack(fill="x",padx=8,pady=8)
        self.cards=ctk.CTkScrollableFrame(self.body,fg_color="#F3FAFF")
        self.cards.pack(fill="both",expand=True,padx=8,pady=8)
        for index,(label,fn) in enumerate((
            ("Анкета",self.profile),("Поиск",self.search),("Друзья",self.friends),
            ("Группы",self.parties),("Приглашения",self.invitations),
            ("Уведомления",self.notifications),("Модерация",self.moderation),("Мои нарушения",self.history),("Выйти",self.logout))):
            self.button(nav,label,fn).grid(row=index//4,column=index%4,padx=3,pady=3)
        self.action(self.profile)

    def reset_cards(self):
        for child in self.cards.winfo_children():
            child.destroy()

    def card(self,title,detail=""):
        frame=ctk.CTkFrame(self.cards,fg_color="#DCEFFC",corner_radius=12)
        frame.pack(fill="x",padx=6,pady=6)
        ctk.CTkLabel(frame,text=title,font=("Arial",17,"bold"),text_color="#24577D").pack(anchor="w",padx=12,pady=(8,2))
        if detail:
            ctk.CTkLabel(frame,text=detail,text_color="#24577D",wraplength=570).pack(anchor="w",padx=12,pady=4)
        return frame

    def buttons(self,frame,actions):
        row=ctk.CTkFrame(frame,fg_color="transparent")
        row.pack(fill="x",padx=8,pady=8)
        for label,fn in actions:
            self.button(row,label,fn).pack(side="left",padx=3)

    def mutate(self,path,data,refresh):
        self.api(path,data)
        self.status.configure(text="Действие выполнено")
        refresh()

    def profile(self):
        data=self.api("/me")["data"]
        self.reset_cards()
        self.card(data["nick"],"Личная анкета • скрыта от публичного поиска")

    def search(self):
        self.reset_cards()
        entry=ctk.CTkEntry(self.cards,placeholder_text="Никнейм игрока")
        entry.pack(fill="x",padx=8,pady=8)
        def run():
            players=self.api("/players?"+urlencode({"q":entry.get()}))["data"]
            for widget in results.winfo_children():
                widget.destroy()
            if not players:
                ctk.CTkLabel(results,text="Нет доступных игроков",text_color="#24577D").pack(pady=8)
            for player in players:
                row=ctk.CTkFrame(results,fg_color="#DCEFFC")
                row.pack(fill="x",pady=4)
                ctk.CTkLabel(row,text=player["nick"],text_color="#24577D").pack(side="left",padx=8)
                self.button(row,"Хочу играть вместе",lambda p=player:self.mutate("/friends/request",{"target":p["id"]},run)).pack(side="right",padx=8,pady=6)
        self.button(self.cards,"Найти",run).pack(pady=4)
        results=ctk.CTkFrame(self.cards,fg_color="transparent")
        results.pack(fill="x")

    def friends(self):
        rows=self.api("/friends")["data"]
        self.reset_cards()
        if not rows:
            self.card("Пока нет друзей")
        for player in rows:
            target=player["id"]
            self.buttons(self.card(player["nick"]),[
                ("Чат",lambda t=target:self.chat(t)),
                ("Удалить",lambda t=target:self.mutate("/friends/remove",{"target":t},self.friends)),
                ("Блокировать",lambda t=target:self.mutate("/block",{"target":t},self.friends)),
                ("Жалоба",lambda t=target:self.mutate("/report",{"target":t,"reason":"other"},self.friends))])

    def chat(self,target):
        rows=self.api("/messages?"+urlencode({"target":target}))["data"]
        self.reset_cards()
        phrases={"hello":"Привет!","play_together":"Поиграем вместе?","ready":"Готов!","thanks":"Спасибо!","good_game":"Хорошая игра!","later":"Позже"}
        self.buttons(self.card("Игровой чат","Только готовые фразы"),[("Обновить",lambda:self.chat(target))])
        for item in reversed(rows):
            self.card("Друг" if item["sender"]==target else "Вы",phrases.get(item["phrase"],"Сообщение"))
        for code,label in phrases.items():
            self.button(self.cards,label,lambda p=code:self.mutate("/messages/send",{"target":target,"phrase":p},lambda:self.chat(target))).pack(fill="x",padx=8,pady=3)

    def parties(self):
        rows=self.api("/parties")["data"]
        self.reset_cards()
        self.button(self.cards,"Создать RPG-группу",lambda:self.mutate("/parties/create",{"mode":"rpg"},self.parties)).pack(pady=6)
        for party in rows:
            pid=party["id"]
            frame=self.card("Группа "+str(pid),party["mode"])
            self.buttons(frame,[("Выйти",lambda p=pid:self.mutate("/parties/leave",{"party":p},self.parties))])
            for friend in self.api("/friends")["data"]:
                self.button(frame,"Пригласить "+friend["nick"],lambda p=pid,t=friend["id"]:self.mutate("/parties/invite",{"party":p,"target":t},self.parties)).pack(pady=3)

    def invitations(self):
        rows=self.api("/parties/invitations")["data"]
        self.reset_cards()
        if not rows:
            self.card("Нет приглашений")
        for party in rows:
            pid=party["id"]
            self.buttons(self.card("Приглашение в группу "+str(pid),party["mode"]),[
                ("Принять",lambda p=pid:self.mutate("/parties/join",{"party":p},self.invitations)),
                ("Отклонить",lambda p=pid:self.mutate("/parties/decline",{"party":p},self.invitations))])

    def notifications(self):
        rows=self.api("/notifications")["data"]
        self.reset_cards()
        labels={"friend_match":"Новый друг","message":"Новое сообщение","party_invite":"Приглашение в группу"}
        for item in rows:
            self.buttons(self.card(labels.get(item["kind"],"Уведомление"),"Прочитано" if item["seen"] else "Новое"),[
                ("Прочитано",lambda i=item["id"]:self.mutate("/notifications/seen",{"id":i},self.notifications))])
        if not rows:
            self.card("Нет уведомлений")

    def moderation(self):
        rows=self.api("/moderation/reports")["data"]
        self.reset_cards()
        self.buttons(self.card("Обжалования"),[("Открыть",self.appeal_queue)])
        if not rows:
            self.card("Нет новых жалоб")
        for report in rows:
            self.buttons(self.card("Жалоба "+str(report["id"]),report["reason"]+" • ID игрока "+str(report["target"])),[
                ("Отклонить",lambda i=report["id"]:self.mutate("/moderation/review",{"id":i,"decision":"dismissed"},self.moderation)),
                ("На проверку",lambda i=report["id"]:self.mutate("/moderation/review",{"id":i,"decision":"escalated"},self.moderation))])

    def history(self):
        from datetime import datetime
        rows=self.api("/moderation/history")["data"]
        self.reset_cards()
        if not rows:
            self.card("Нарушений нет","Автоматическая защита SparkyFriends")
        reasons={"spam":"Превышение лимита сообщений","external_contact":"Внешняя ссылка","personal_contact":"Контактные данные","unsafe_contact":"Запрос личных данных","free_text_disabled":"Свободный текст пока отключён","invalid_profile":"Недопустимое поле анкеты"}
        statuses={"pending":"На рассмотрении","accepted":"Обжалование принято","rejected":"Обжалование отклонено"}
        for item in rows:
            status=item.get("appeal_status")
            detail=reasons.get(item["reason"],"Отклонённый контент")
            if item["muted_until"] and status!="accepted":
                detail+=" • Ограничение до "+datetime.fromtimestamp(item["muted_until"]).strftime("%d.%m.%Y %H:%M")
            if status:
                detail+=" • "+statuses.get(status,"Рассмотрено")
            frame=self.card("Запись №"+str(item["id"]),detail)
            if not status:
                self.buttons(frame,[("Обжаловать",lambda i=item["id"]:self.mutate("/moderation/appeal",{"id":i},self.history))])

    def appeal_queue(self):
        rows=self.api("/moderation/appeals")["data"]
        self.reset_cards()
        if not rows:
            self.card("Нет ожидающих обжалований")
        for item in rows:
            self.buttons(self.card("Обжалование №"+str(item["event_id"]),item["reason"]),[
                ("Принять",lambda i=item["event_id"]:self.mutate("/moderation/appeal/review",{"id":i,"decision":"accepted"},self.appeal_queue)),
                ("Отклонить",lambda i=item["event_id"]:self.mutate("/moderation/appeal/review",{"id":i,"decision":"rejected"},self.appeal_queue))])

    def logout(self):
        try:
            self.api("/logout",{})
        finally:
            self.token=None
            self.login_view()
