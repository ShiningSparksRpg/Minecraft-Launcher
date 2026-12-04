"""Opt-in local development UI for SparkyFriends."""
import json
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.error import HTTPError
import customtkinter as ctk

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

class FriendsWindow(ctk.CTkToplevel):
    def __init__(self,parent):
        super().__init__(parent,fg_color="#EAF6FF")
        self.title("SparkyFriends")
        self.geometry("760x640")
        self.token=None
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
        request=Request("http://127.0.0.1:8765"+path,data=None if data is None else json.dumps(data).encode(),headers=headers)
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
        self.output=ctk.CTkTextbox(self.body,wrap="word",fg_color="#F3FAFF",text_color="#24577D")
        self.output.pack(fill="both",expand=True,padx=8,pady=8)
        def show(path):
            result=self.api(path)["data"]
            self.output.delete("1.0","end")
            self.output.insert("end",json.dumps(result,ensure_ascii=False,indent=2))
        for index,(label,path) in enumerate((("Анкета","/me"),("Друзья","/friends"),("Группы","/parties"),("Приглашения","/parties/invitations"),("Уведомления","/notifications"),("Модерация","/moderation/reports"))):
            self.button(nav,label,lambda p=path:show(p)).grid(row=index//3,column=index%3,padx=4,pady=4)
        target=ctk.CTkEntry(self.body,placeholder_text="ID друга")
        target.pack(pady=4)
        self.button(self.body,"История сообщений",lambda:show("/messages?target="+str(int(target.get())))).pack(pady=4)
        self.button(self.body,"Привет!",lambda:self.api("/messages/send",{"target":int(target.get()),"phrase":"hello"})).pack(pady=4)
        self.button(self.body,"Создать RPG-группу",lambda:self.api("/parties/create",{"mode":"rpg"})).pack(pady=4)
        def logout():
            try:
                self.api("/logout",{})
            finally:
                self.token=None
                self.login_view()
        self.button(self.body,"Выйти",logout).pack(pady=8)
