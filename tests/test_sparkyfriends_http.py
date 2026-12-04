import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from social_api.store import SocialStore
from social_api.http_api import make_server

class SocialHTTPTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store=SocialStore(Path(self.temp.name)/"test.db")
        self.server=make_server(self.store)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.addCleanup(self.close_server)
        self.base="http://127.0.0.1:"+str(self.server.server_port)

    def close_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(3)

    def call(self,path,data=None,token=None):
        headers={}
        if token: headers["Authorization"]="Bearer "+token
        if data is not None: headers["Content-Type"]="application/json"
        request=Request(self.base+path,data=None if data is None else json.dumps(data).encode(),headers=headers)
        try:
            response=urlopen(request,timeout=5)
        except HTTPError as exc:
            response=exc
        with response:
            return response.status,json.load(response)

    def account(self,nick):
        payload={"nick":nick,"password":"test-password-123"}
        self.assertEqual(self.call("/register",payload)[0],201)
        status,result=self.call("/login",payload)
        self.assertEqual(status,200)
        token=result["token"]
        return self.call("/me",token=token)[1]["data"]["id"],token

    def test_http_boundary_security(self):
        import http.client
        def raw(headers, method="GET", path="/health", body=None):
            conn=http.client.HTTPConnection("127.0.0.1",self.server.server_port,timeout=5)
            try:
                conn.putrequest(method,path,skip_host=True)
                for key,value in headers:
                    conn.putheader(key,value)
                conn.endheaders(body)
                response=conn.getresponse()
                response.read()
                return response.status
            finally:
                conn.close()
        host=("Host","127.0.0.1:"+str(self.server.server_port))
        self.assertEqual(raw([host]),200)
        self.assertEqual(raw([("Host","example.org")]),403)
        self.assertEqual(raw([]),403)
        self.assertEqual(raw([host,host]),403)
        self.assertEqual(raw([host,("Origin","https://example.org")]),403)
        _,token=self.account("SecurityFox")
        auth=("Authorization","Bearer "+token)
        content=("Content-Type","application/json")
        self.assertEqual(raw([host,auth,content,("Content-Length","2"),("Content-Length","2")],"POST","/logout",b"{}"),400)
        self.assertEqual(raw([host,auth,content,("Content-Length","8193")],"POST","/logout"),400)
        self.assertEqual(raw([host,auth,content,("Transfer-Encoding","chunked")],"POST","/logout"),400)
        self.assertEqual(raw([host,auth],path="/players?"+"&".join("x"+str(i)+"=1" for i in range(17))),400)
        self.assertEqual(self.call("/me",token=token)[0],200)

    def test_moderation_permissions(self):
        a,ta=self.account("SnowFox")
        b,tb=self.account("IceWolf")
        m,tm=self.account("ModOwl")
        self.assertEqual(self.call("/moderation/reports")[0],401)
        self.assertEqual(self.call("/moderation/reports",token=ta)[0],403)
        self.assertEqual(self.call("/report",{"target":b,"reason":"spam"},ta)[0],200)
        self.assertEqual(self.call("/moderation/review",{"id":1,"decision":"dismissed"},ta)[0],403)
        with self.store.db() as db:
            db.executemany("INSERT INTO moderators(user_id) VALUES(?)",[(a,),(b,),(m,)])
        for token in (ta,tb):
            self.assertEqual(self.call("/moderation/reports",token=token)[1]["data"],[])
            self.assertEqual(self.call("/moderation/review",{"id":1,"decision":"dismissed"},token)[0],400)
        status,result=self.call("/moderation/reports",token=tm)
        self.assertEqual(status,200)
        report=result["data"][0]["id"]
        self.assertEqual(self.call("/moderation/review",{"id":report,"decision":"escalated"},tm)[0],200)
        self.assertEqual(self.call("/moderation/reports",token=tm)[1]["data"],[])
        self.assertEqual(self.call("/moderation/review",{"id":report,"decision":"dismissed"},tm)[0],400)

    def test_block_and_unfriend_revoke_party_access(self):
        a,ta=self.account("PartyFox")
        b,tb=self.account("PartyWolf")
        c,tc=self.account("PartyOwl")
        with self.store.db() as db:
            db.execute("UPDATE accounts SET discoverable=1 WHERE id IN (?,?,?)",(a,b,c))
        for target,token in ((b,tb),(c,tc)):
            self.call("/friends/request",{"target":target},ta)
            self.call("/friends/request",{"target":a},token)
        party=self.call("/parties/create",{"mode":"rpg"},ta)[1]["data"]
        self.assertEqual(self.call("/parties/invite",{"party":party,"target":b},ta)[0],200)
        self.assertEqual(self.call("/parties/join",{"party":party},tb)[0],200)
        self.assertEqual(self.call("/parties/invite",{"party":party,"target":c},ta)[0],200)
        self.assertEqual(self.call("/friends/remove",{"target":c},ta)[0],200)
        self.assertEqual(self.call("/parties/invitations",token=tc)[1]["data"],[])
        self.assertEqual(self.call("/parties/join",{"party":party},tc)[0],400)
        self.assertEqual(self.call("/block",{"target":b},ta)[0],200)
        self.assertEqual(self.call("/parties",token=tb)[1]["data"],[])
        self.assertEqual(self.call("/parties/join",{"party":party},tb)[0],400)
        self.assertEqual(self.call("/parties",token=ta)[1]["data"][0]["id"],party)

    def test_automod_spam_and_appeal(self):
        from unittest.mock import patch
        import time
        a,ta=self.account("SnowFox")
        b,tb=self.account("IceWolf")
        with self.store.db() as db:
            db.execute("UPDATE accounts SET discoverable=1 WHERE id IN (?,?)",(a,b))
        self.call("/friends/request",{"target":b},ta)
        self.call("/friends/request",{"target":a},tb)
        self.assertEqual(self.call("/profile",{"discoverable":False,"bio":"https://example.org"},ta)[0],400)
        self.assertEqual(self.call("/messages/send",{"target":b,"phrase":"send me your password"},ta)[0],400)
        history=self.call("/moderation/history",token=ta)[1]["data"]
        self.assertEqual({e["reason"] for e in history},{"external_contact","unsafe_contact"})
        self.assertEqual(self.call("/moderation/history",token=tb)[1]["data"],[])
        payload={"target":b,"phrase":"hello"}
        now=int(time.time())
        for offset in (0,61):
            with patch("social_api.store.time.time",return_value=now+offset):
                for _ in range(10):
                    self.assertEqual(self.call("/messages/send",payload,ta)[0],200)
                self.assertEqual(self.call("/messages/send",payload,ta)[0],400)
        events=self.call("/moderation/history",token=ta)[1]["data"]
        mute=next(e for e in events if e["muted_until"]>now)
        self.assertEqual(mute["muted_until"],now+61+900)
        with patch("social_api.store.time.time",return_value=now+122):
            self.assertEqual(self.call("/messages/send",payload,ta)[0],400)
            self.assertEqual(self.call("/moderation/appeal",{"id":mute["id"]},tb)[0],400)
            self.assertEqual(self.call("/moderation/appeal",{"id":mute["id"]},ta)[0],200)
            self.assertEqual(self.call("/moderation/appeals",token=tb)[0],403)
            with self.store.db() as db:
                db.execute("INSERT INTO moderators(user_id) VALUES(?)",(b,))
            self.assertEqual(self.call("/moderation/appeal/review",{"id":mute["id"],"decision":"accepted"},tb)[0],200)
            self.assertEqual(self.call("/messages/send",payload,ta)[0],200)

    def test_auth_privacy_logout(self):
        self.assertEqual(self.call("/me")[0],401)
        _,token=self.account("SnowFox")
        self.assertEqual(self.call("/me",token=token)[1]["data"]["discoverable"],0)
        self.assertEqual(self.call("/profile",{"discoverable":True},token)[0],400)
        self.assertEqual(self.call("/logout",{},token)[0],200)
        self.assertEqual(self.call("/me",token=token)[0],401)

    def test_friend_chat_party_and_block(self):
        a,ta=self.account("SnowFox")
        b,tb=self.account("IceWolf")
        # Synthetic fixtures only: public discovery remains disabled via API.
        with self.store.db() as db:
            db.execute("UPDATE accounts SET discoverable=1 WHERE id IN (?,?)",(a,b))
        self.assertEqual(self.call("/messages/send",{"target":b,"phrase":"hello"},ta)[0],400)
        self.assertEqual(self.call("/friends/request",{"target":b},ta)[1]["data"],False)
        self.assertEqual(self.call("/friends/request",{"target":a},tb)[1]["data"],True)
        self.assertEqual(self.call("/friends",token=ta)[1]["data"][0]["id"],b)
        self.assertEqual(self.call("/messages/send",{"target":b,"phrase":"hello"},ta)[0],200)
        self.assertEqual(self.call("/messages?target="+str(a),token=tb)[1]["data"][0]["phrase"],"hello")
        party=self.call("/parties/create",{"mode":"rpg"},ta)[1]["data"]
        self.assertEqual(self.call("/parties/join",{"party":party},tb)[0],400)
        self.assertEqual(self.call("/parties/invite",{"party":party,"target":b},ta)[0],200)
        self.assertEqual(self.call("/parties/invitations",token=tb)[1]["data"][0]["id"],party)
        self.assertEqual(self.call("/parties/join",{"party":party},tb)[0],200)
        self.assertEqual(self.call("/block",{"target":a},tb)[0],200)
        self.assertEqual(self.call("/messages/send",{"target":b,"phrase":"hello"},ta)[0],400)
        self.assertEqual(self.call("/friends",token=ta)[1]["data"],[])

if __name__=="__main__":
    unittest.main()
