"""Loopback-only SparkyFriends development HTTP API. Not production hosting."""
import json
import sqlite3
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlsplit, parse_qs
from .store import SocialStore, SocialError

def make_server(store, port=0):
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(5)

        def log_message(self, *args):
            pass

        def respond(self, status, data):
            body=json.dumps(data,ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type","application/json; charset=utf-8")
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Content-Length",str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def token(self):
            value=self.headers.get("Authorization","")
            if not value.startswith("Bearer "):
                raise SocialError("Unauthorized")
            return value[7:]

        def body(self):
            if self.headers.get("Transfer-Encoding"):
                raise SocialError("Unsupported encoding")
            lengths=self.headers.get_all("Content-Length") or []
            if len(lengths)!=1:
                raise SocialError("Invalid content length")
            length=int(lengths[0])
            if not 0<length<=8192 or self.headers.get_content_type()!="application/json":
                raise SocialError("Invalid request body")
            data=json.loads(self.rfile.read(length))
            if not isinstance(data,dict):
                raise SocialError("Invalid request body")
            return data

        def do_GET(self):
            self.route("GET")

        def do_POST(self):
            self.route("POST")

        def route(self,method):
            try:
                expected_host="127.0.0.1:"+str(self.server.server_port)
                if self.headers.get_all("Host") != [expected_host]:
                    self.respond(403,{"error":"Invalid host"})
                    return
                if self.headers.get("Origin"):
                    self.respond(403,{"error":"Browser access disabled"})
                    return
                url=urlsplit(self.path)
                path=url.path
                if method=="GET" and path=="/health":
                    self.respond(200,{"service":"SparkyFriends","mode":"development"})
                    return
                if method=="POST" and path in ("/register","/login"):
                    now=time.monotonic()
                    attempts=self.server.auth_attempts
                    attempts[:]=[t for t in attempts if t>now-60]
                    if len(attempts)>=10:
                        self.respond(429,{"error":"Try again later"})
                        return
                    attempts.append(now)
                    d=self.body()
                    if path=="/register":
                        store.register(d["nick"],d["password"])
                        self.respond(201,{"ok":True})
                    else:
                        self.respond(200,{"token":store.login(d["nick"],d["password"])})
                    return
                try:
                    token=self.token()
                    user=store.authenticate(token)
                except SocialError:
                    self.respond(401,{"error":"Unauthorized"})
                    return
                if method=="GET":
                    q=parse_qs(url.query,max_num_fields=16)
                    routes={"/moderation/history":lambda:store.moderation_history(user),"/moderation/appeals":lambda:store.pending_appeals(user),"/moderation/reports":lambda:store.moderation_queue(user),"/me":lambda:store.own_profile(user),"/players":lambda:store.search(user,q.get("q",[""])[0]),"/friends":lambda:store.friends(user),"/notifications":lambda:store.notifications(user),"/parties":lambda:store.parties(user),"/parties/invitations":lambda:store.invitations(user),"/messages":lambda:store.messages(user,int(q["target"][0]))}
                    if path in routes:
                        self.respond(200,{"data":routes[path]()})
                        return
                elif method=="POST":
                    d=self.body()
                    def target():
                        value=d["target"]
                        if type(value) is not int or not 0<value<=9223372036854775807:
                            raise SocialError("Invalid target")
                        return value
                    routes={"/moderation/appeal":lambda:store.appeal(user,d["id"]),"/moderation/appeal/review":lambda:store.review_appeal(user,d["id"],d["decision"]),"/moderation/review":lambda:store.review_report(user,d["id"],d["decision"]),"/logout":lambda:store.logout(token),"/profile":lambda:store.profile(user,**d),"/friends/request":lambda:store.request_friend(user,target()),"/friends/remove":lambda:store.remove_friend(user,target()),"/block":lambda:store.block(user,target()),"/report":lambda:store.report(user,target(),d["reason"]),"/notifications/seen":lambda:store.mark_seen(user,d["id"]),"/messages/send":lambda:store.send_message(user,target(),d["phrase"]),"/parties/create":lambda:store.create_party(user,d["mode"]),"/parties/invite":lambda:store.invite_party(user,d["party"],target()),"/parties/join":lambda:store.join_party(user,d["party"]),"/parties/decline":lambda:store.decline_invitation(user,d["party"]),"/parties/leave":lambda:store.leave_party(user,d["party"])}
                    if path in routes:
                        self.respond(200,{"ok":True,"data":routes[path]()})
                        return
                self.respond(404,{"error":"Not found"})
            except SocialError as exc:
                self.respond(403 if str(exc)=="Forbidden" else 400,{"error":"Request rejected"})
            except (ValueError,TypeError,KeyError,OverflowError,sqlite3.IntegrityError):
                self.respond(400,{"error":"Request rejected"})
            except sqlite3.Error:
                self.respond(503,{"error":"Service unavailable"})

    server=HTTPServer(("127.0.0.1",port),Handler)
    server.auth_attempts=[]
    return server

if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description="SparkyFriends local development API")
    parser.add_argument("--db",required=True)
    parser.add_argument("--port",type=int,default=8765)
    args=parser.parse_args()
    with make_server(SocialStore(args.db),args.port) as server:
        server.serve_forever()
