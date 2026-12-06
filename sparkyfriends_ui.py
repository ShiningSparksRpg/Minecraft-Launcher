"""Opt-in local development UI for SparkyFriends."""
import json
import queue
import threading
from urllib.parse import urlencode
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.error import HTTPError
import customtkinter as ctk
from tkinter import messagebox

class InvalidApiResponse(ValueError):
    """The local service replied, but its response could not be used."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

class FriendsContent:
    def build_content(self,port):
        self.token=None
        self.busy=False
        self.poll_id=None
        self.unread_only=False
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
        if not isinstance(path, str) or not path.startswith("/") or path.startswith("//") or any(ch in path for ch in "\\#\r\n"):
            raise ValueError("Invalid local API path")
        headers={"Accept":"application/json"}
        if self.token:
            headers["Authorization"]="Bearer "+self.token
        if data is not None:
            headers["Content-Type"]="application/json"
        request=Request(self.base_url+path,data=None if data is None else json.dumps(data).encode(),headers=headers)
        with self.opener.open(request,timeout=2) as response:
            raw = response.read(262145)
            if len(raw) > 262144:
                raise InvalidApiResponse("Local API response exceeds size limit")
            try:
                payload = json.loads(raw.decode("utf-8"))
            except (UnicodeError, ValueError, RecursionError) as exc:
                raise InvalidApiResponse("Invalid local API response") from exc
            if not isinstance(payload, dict):
                raise InvalidApiResponse("Invalid local API response")
            return payload

    def request_async(self,path,data,success):
        if self.busy:
            return
        self.busy=True
        self.status.configure(text="Загрузка…")
        result=queue.Queue(maxsize=1)
        def worker():
            try:
                result.put((True,self.api(path,data)))
            except Exception as exc:
                result.put((False,exc))
        def poll():
            try:
                ok,value=result.get_nowait()
            except queue.Empty:
                self.poll_id=self.after(30,poll)
                return
            self.poll_id=None
            self.busy=False
            if ok:
                self.status.configure(text="Готово")
                self.action(lambda:success(value))
            else:
                self.handle_request_failure(value)
        try:
            threading.Thread(target=worker,daemon=True).start()
        except RuntimeError as error:
            self.busy=False
            self.handle_request_failure(error)
            return
        self.poll_id=self.after(30,poll)

    def handle_request_failure(self, error):
        if isinstance(error, HTTPError):
            if error.code == 401 and self.token is not None:
                self.token = None
                self.unread_only = False
                self.login_view()
                self.status.configure(text="Сессия завершена. Войдите в локальный аккаунт снова.")
            else:
                self.status.configure(text=f"Запрос отклонён ({error.code})")
        elif isinstance(error, InvalidApiResponse):
            self.status.configure(text="Некорректный ответ SparkyFriends. Повторите запрос.")
        else:
            self.status.configure(text="Локальный API недоступен")

    def destroy(self):
        if self.poll_id is not None:
            self.after_cancel(self.poll_id)
            self.poll_id=None
        super().destroy()

    def action(self,fn):
        try:
            fn()
        except InvalidApiResponse as exc:
            self.handle_request_failure(exc)
        except HTTPError as exc:
            self.handle_request_failure(exc)
        except Exception:
            self.status.configure(text="Локальный SparkyFriends API недоступен или запрос некорректен.")

    def clear(self):
        for child in self.body.winfo_children():
            child.destroy()

    def button(self,parent,text,command):
        return ctk.CTkButton(parent,text=text,fg_color="#377DAA",hover_color="#29658E",command=lambda:None if self.busy else self.action(command))

    def login_view(self):
        self.clear()
        nick=ctk.CTkEntry(self.body,placeholder_text="Игровой никнейм",width=280)
        nick.pack(pady=(30,8))
        password=ctk.CTkEntry(self.body,placeholder_text="Отдельный тестовый пароль",show="*",width=280)
        password.pack(pady=8)
        def auth(register):
            data={"nick":nick.get(),"password":password.get()}
            password.delete(0,"end")
            def complete(response):
                if register:
                    self.status.configure(text="Аккаунт создан. Теперь войдите.")
                else:
                    token = response.get("token")
                    if not isinstance(token, str) or not 1 <= len(token) <= 4096 or not token.isascii() or any(ch.isspace() or not ch.isprintable() for ch in token):
                        raise InvalidApiResponse("Invalid login token")
                    self.token=token
                    self.dashboard()
            self.request_async("/register" if register else "/login",data,complete)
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
        self.request_async(path,data,lambda response:refresh())

    def profile(self):
        self.request_async("/me",None,lambda response:self.render_profile(response["data"]))

    def render_profile(self,data):
        self.reset_cards()
        self.card(data["nick"],"Личная анкета • данные видны только вам")
        frame=self.card("Игровые предпочтения","Выберите режим, язык и версию Minecraft.")
        modes={"Не выбран":"","Выживание":"survival","Творчество":"creative","RPG":"rpg","PvP":"pvp"}
        languages={"Не выбран":"","Русский":"ru","English":"en","Deutsch":"de","Français":"fr","Español":"es"}
        versions={"Не выбрана":"","1.21.11":"1.21.11","1.21.1":"1.21.1","1.20.1":"1.20.1","1.16.5":"1.16.5","1.12.2":"1.12.2"}
        current=data.get("version","")
        if current and current not in versions.values():
            versions[current]=current
        fields=[]
        for title,choices,key in (("Режим",modes,"mode"),("Язык",languages,"language"),("Версия",versions,"version")):
            ctk.CTkLabel(frame,text=title,text_color="#24577D").pack(anchor="w",padx=12)
            field=ctk.CTkOptionMenu(frame,values=list(choices),fg_color="#377DAA",button_color="#29658E")
            field.set(next((label for label,value in choices.items() if value==data.get(key,"")),next(iter(choices))))
            field.pack(fill="x",padx=12,pady=(0,8))
            fields.append((key,choices,field))
        def save():
            payload={key:choices[field.get()] for key,choices,field in fields}
            payload.update(discoverable=False,bio="")
            self.mutate("/profile",payload,self.profile)
        self.button(frame,"Сохранить анкету",save).pack(pady=10)
        privacy=self.card("Конфиденциальность","Закрытый тест: публичный поиск и свободный текст отключены.")
        ctk.CTkLabel(privacy,text="Видимость анкеты: только я",text_color="#24577D").pack(anchor="w",padx=12,pady=8)
        self.buttons(privacy,[("Мои нарушения",self.history)])

    def search(self):
        self.reset_cards()
        entry=ctk.CTkEntry(self.cards,placeholder_text="Никнейм игрока")
        entry.pack(fill="x",padx=8,pady=8)
        def run():
            query=entry.get().strip()
            if len(query)<2:
                self.status.configure(text="Введите не менее двух символов для поиска.")
                entry.focus_set()
                return
            self.request_async("/players?"+urlencode({"q":query}),None,lambda response:render(response["data"]))
        def render(players):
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
        self.request_async("/friends",None,lambda response:self.render_friends(response["data"]))

    def render_friends(self,rows):
        if not isinstance(rows, list) or any(
            not isinstance(player, dict) or type(player.get("id")) is not int
            or player["id"] < 1 or not isinstance(player.get("nick"), str)
            or not player["nick"].strip() for player in rows
        ):
            raise InvalidApiResponse("Invalid friend list")
        self.reset_cards()
        if not rows:
            self.card("Пока нет друзей")
        for player in rows:
            target=player["id"]
            self.buttons(self.card(player["nick"],"Взаимная дружба • общение готовыми фразами"),[
                ("Чат",lambda t=target:self.chat(t)),
                ("Удалить",lambda t=target:self.mutate("/friends/remove",{"target":t},self.friends)),
                ("Блокировать",lambda t=target,n=player["nick"]:self.confirm_block(t,n)),
                ("Жалоба",lambda t=target:self.mutate("/report",{"target":t,"reason":"other"},self.friends))])

    def confirm_block(self,target,nick):
        if messagebox.askyesno("Блокировка игрока",f"Заблокировать {nick}? Дружба будет удалена, общение и совместные группы ограничены.",parent=self):
            self.mutate("/block",{"target":target},self.friends)

    def chat(self,target):
        self.request_async("/messages?"+urlencode({"target":target}),None,lambda response:self.render_chat(target,response["data"]))

    def render_chat(self,target,rows):
        if type(target) is not int or target < 1 or not isinstance(rows, list) or any(
            not isinstance(item, dict) or type(item.get("sender")) is not int
            or item["sender"] < 1 or not isinstance(item.get("phrase"), str) for item in rows
        ):
            raise InvalidApiResponse("Invalid chat history")
        self.reset_cards()
        phrases={"hello":"Привет!","play_together":"Поиграем вместе?","ready":"Готов!","thanks":"Спасибо!","good_game":"Хорошая игра!","later":"Позже"}
        self.buttons(self.card("Игровой чат","Только готовые фразы"),[("Обновить",lambda:self.chat(target))])
        if not rows:
            self.card("Начните общение","Здесь появится история ваших игровых сообщений.")
        for item in reversed(rows):
            self.card("Друг" if item["sender"]==target else "Вы",phrases.get(item["phrase"],"Сообщение"))
        for code,label in phrases.items():
            self.button(self.cards,label,lambda p=code:self.mutate("/messages/send",{"target":target,"phrase":p},lambda:self.chat(target))).pack(fill="x",padx=8,pady=3)

    def parties(self):
        self.request_async("/parties",None,lambda response:self.request_async("/friends",None,lambda friends:self.render_parties(response["data"],friends["data"])))

    @staticmethod
    def _valid_party_rows(rows):
        return isinstance(rows, list) and all(
            isinstance(item, dict) and type(item.get("id")) is int
            and item["id"] > 0 and isinstance(item.get("mode"), str)
            for item in rows
        )

    def render_parties(self,rows,friends):
        if not self._valid_party_rows(rows) or not isinstance(friends, list) or any(
            not isinstance(item, dict) or type(item.get("id")) is not int
            or item["id"] < 1 or not isinstance(item.get("nick"), str)
            or not item["nick"].strip() for item in friends
        ):
            raise InvalidApiResponse("Invalid party list")
        self.reset_cards()
        self.button(self.cards,"Создать RPG-группу",lambda:self.mutate("/parties/create",{"mode":"rpg"},self.parties)).pack(pady=6)
        if not rows:
            self.card("Вы пока не состоите в группах","Создайте RPG-группу и пригласите друзей.")
        for party in rows:
            pid=party["id"]
            frame=self.card("Группа "+str(pid),party["mode"])
            self.buttons(frame,[("Выйти",lambda p=pid:self.mutate("/parties/leave",{"party":p},self.parties))])
            for friend in friends:
                self.button(frame,"Пригласить "+friend["nick"],lambda p=pid,t=friend["id"]:self.mutate("/parties/invite",{"party":p,"target":t},self.parties)).pack(pady=3)

    def invitations(self):
        self.request_async("/parties/invitations",None,lambda response:self.render_invitations(response["data"]))

    def render_invitations(self,rows):
        if not self._valid_party_rows(rows):
            raise InvalidApiResponse("Invalid invitation list")
        self.reset_cards()
        if not rows:
            self.card("Нет приглашений")
        for party in rows:
            pid=party["id"]
            self.buttons(self.card("Приглашение в группу "+str(pid),party["mode"]),[
                ("Принять",lambda p=pid:self.mutate("/parties/join",{"party":p},self.invitations)),
                ("Отклонить",lambda p=pid:self.mutate("/parties/decline",{"party":p},self.invitations))])

    def notifications(self):
        self.request_async("/notifications",None,lambda response:self.render_notifications(response["data"]))

    def render_notifications(self,rows):
        if not isinstance(rows, list) or any(
            not isinstance(item, dict) or type(item.get("seen")) is not bool
            or type(item.get("id")) is not int or item["id"] < 1
            or not isinstance(item.get("kind"), str) for item in rows
        ):
            raise InvalidApiResponse("Invalid notification list")
        self.reset_cards()
        unread=sum(not item["seen"] for item in rows)
        header=self.card("Уведомления",f"Непрочитанные в списке: {unread}")
        def toggle_filter():
            self.unread_only=not self.unread_only
            self.render_notifications(rows)
        self.buttons(header,[("Все" if self.unread_only else "Непрочитанные",toggle_filter),
                             ("Обновить",self.notifications)])
        labels={"friend_match":"Новый друг","message":"Новое сообщение","party_invite":"Приглашение в группу","moderation_warning":"Предупреждение модерации","moderation_mute":"Временное ограничение","appeal_accepted":"Обжалование принято","appeal_rejected":"Обжалование отклонено"}
        visible=[item for item in rows if not self.unread_only or not item["seen"]]
        for item in visible:
            frame=self.card(labels.get(item["kind"],"Уведомление"),"Прочитано" if item["seen"] else "Новое")
            if not item["seen"]:
                self.buttons(frame,[("Отметить прочитанным",lambda i=item["id"]:self.mutate("/notifications/seen",{"id":i},self.notifications))])
        if not visible:
            self.card("Нет непрочитанных уведомлений" if self.unread_only else "Нет уведомлений")

    def moderation(self):
        self.request_async("/moderation/reports",None,lambda response:self.render_moderation(response["data"]))

    def render_moderation(self,rows):
        self.reset_cards()
        self.buttons(self.card("Обжалования"),[("Открыть",self.appeal_queue)])
        if not rows:
            self.card("Нет новых жалоб")
        for report in rows:
            self.buttons(self.card("Жалоба "+str(report["id"]),report["reason"]+" • ID игрока "+str(report["target"])),[
                ("Отклонить",lambda i=report["id"]:self.mutate("/moderation/review",{"id":i,"decision":"dismissed"},self.moderation)),
                ("На проверку",lambda i=report["id"]:self.mutate("/moderation/review",{"id":i,"decision":"escalated"},self.moderation))])

    def history(self):
        self.request_async("/moderation/history",None,lambda response:self.render_history(response["data"]))

    def render_history(self,rows):
        from datetime import datetime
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
        self.request_async("/moderation/appeals",None,lambda response:self.render_appeal_queue(response["data"]))

    def render_appeal_queue(self,rows):
        self.reset_cards()
        if not rows:
            self.card("Нет ожидающих обжалований")
        for item in rows:
            self.buttons(self.card("Обжалование №"+str(item["event_id"]),item["reason"]),[
                ("Принять",lambda i=item["event_id"]:self.mutate("/moderation/appeal/review",{"id":i,"decision":"accepted"},self.appeal_queue)),
                ("Отклонить",lambda i=item["event_id"]:self.mutate("/moderation/appeal/review",{"id":i,"decision":"rejected"},self.appeal_queue))])

    def logout(self):
        def complete(response):
            self.token=None
            self.unread_only=False
            self.login_view()
        self.request_async("/logout",{},complete)


class FriendsPanel(FriendsContent,ctk.CTkFrame):
    def __init__(self,parent,port=8765):
        super().__init__(parent,fg_color="#EAF6FF")
        self.build_content(port)

class FriendsWindow(FriendsContent,ctk.CTkToplevel):
    def __init__(self,parent,port=8765):
        super().__init__(parent,fg_color="#EAF6FF")
        self.title("SparkyFriends")
        self.geometry("820x700")
        self.minsize(720,580)
        self.build_content(port)
