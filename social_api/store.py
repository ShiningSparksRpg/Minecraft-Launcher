"""SparkyFriends: isolated gaming-friend service, local development only."""
import sqlite3
import secrets
import hashlib
import hmac
import re
import time
from contextlib import contextmanager
from .automod import inspect_profile, inspect_message

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts(id INTEGER PRIMARY KEY, nick TEXT UNIQUE COLLATE NOCASE NOT NULL, salt TEXT NOT NULL, password TEXT NOT NULL, discoverable INTEGER NOT NULL DEFAULT 0, bio TEXT NOT NULL DEFAULT '', mode TEXT NOT NULL DEFAULT '', language TEXT NOT NULL DEFAULT '', version TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES accounts(id), expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS likes(sender INTEGER REFERENCES accounts(id), recipient INTEGER REFERENCES accounts(id), PRIMARY KEY(sender,recipient));
CREATE TABLE IF NOT EXISTS blocks(sender INTEGER REFERENCES accounts(id), recipient INTEGER REFERENCES accounts(id), PRIMARY KEY(sender,recipient));
CREATE TABLE IF NOT EXISTS reports(id INTEGER PRIMARY KEY, reporter INTEGER REFERENCES accounts(id), target INTEGER REFERENCES accounts(id), reason TEXT NOT NULL, created INTEGER NOT NULL, UNIQUE(reporter,target));
CREATE TABLE IF NOT EXISTS notifications(id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES accounts(id), kind TEXT NOT NULL, created INTEGER NOT NULL, seen INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS moderation_events(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES accounts(id), reason TEXT NOT NULL, created INTEGER NOT NULL, muted_until INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS moderation_events_user ON moderation_events(user_id,created);
CREATE TABLE IF NOT EXISTS appeals(event_id INTEGER PRIMARY KEY REFERENCES moderation_events(id), created INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'pending');
CREATE TABLE IF NOT EXISTS appeal_reviews(event_id INTEGER PRIMARY KEY REFERENCES appeals(event_id), moderator INTEGER NOT NULL REFERENCES accounts(id), decision TEXT NOT NULL, created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS moderators(user_id INTEGER PRIMARY KEY REFERENCES accounts(id));
CREATE TABLE IF NOT EXISTS report_reviews(report_id INTEGER PRIMARY KEY REFERENCES reports(id), moderator INTEGER NOT NULL REFERENCES accounts(id), decision TEXT NOT NULL, created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, sender INTEGER NOT NULL REFERENCES accounts(id), recipient INTEGER NOT NULL REFERENCES accounts(id), phrase TEXT NOT NULL, created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS parties(id INTEGER PRIMARY KEY, owner INTEGER NOT NULL REFERENCES accounts(id), mode TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS party_members(party INTEGER REFERENCES parties(id) ON DELETE CASCADE, user_id INTEGER REFERENCES accounts(id), PRIMARY KEY(party,user_id));
CREATE TABLE IF NOT EXISTS party_invites(party INTEGER REFERENCES parties(id) ON DELETE CASCADE, user_id INTEGER REFERENCES accounts(id), PRIMARY KEY(party,user_id));
"""
class SocialError(ValueError):
    pass

class SocialStore:
    def __init__(self, path):
        self.path = str(path)
        with self.db() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def db(self):
        conn = sqlite3.connect(self.path, timeout=5)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    @staticmethod
    def _password(password, salt):
        if not isinstance(password,str) or not 12 <= len(password) <= 128:
            raise SocialError("Password must contain 12–128 characters")
        return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384,r=8,p=1).hex()

    def register(self,nick,password):
        if not isinstance(nick,str) or not re.fullmatch(r"[A-Za-z0-9_]{3,16}",nick):
            raise SocialError("Invalid gaming nickname")
        salt=secrets.token_hex(16)
        digest=self._password(password,salt)
        try:
            with self.db() as db:
                return db.execute("INSERT INTO accounts(nick,salt,password) VALUES(?,?,?)",(nick,salt,digest)).lastrowid
        except sqlite3.IntegrityError as exc:
            raise SocialError("Nickname unavailable") from exc

    def login(self,nick,password):
        with self.db() as db:
            row=db.execute("SELECT id,salt,password FROM accounts WHERE nick=?",(nick,)).fetchone()
            digest=self._password(password,row["salt"] if row else "00"*16)
            if not row or not hmac.compare_digest(digest,row["password"]):
                raise SocialError("Invalid credentials")
            token=secrets.token_urlsafe(32)
            db.execute("DELETE FROM sessions WHERE expires<=?",(int(time.time()),))
            db.execute("INSERT INTO sessions VALUES(?,?,?)",(self._token(token),row["id"],int(time.time())+86400))
            return token

    @staticmethod
    def _token(token):
        return hashlib.sha256(token.encode()).hexdigest()

    def authenticate(self,token):
        if not isinstance(token,str) or len(token)>128:
            raise SocialError("Unauthorized")
        with self.db() as db:
            row=db.execute("SELECT user_id FROM sessions WHERE token=? AND expires>?",(self._token(token),int(time.time()))).fetchone()
            if not row:
                raise SocialError("Unauthorized")
            return row["user_id"]

    def logout(self,token):
        with self.db() as db:
            db.execute("DELETE FROM sessions WHERE token=?",(self._token(token),))

    def profile(self,user,*,discoverable,bio="",mode="",language="",version=""):
        if type(discoverable) is not bool:
            raise SocialError("Invalid privacy setting")
        for value,limit in ((bio,160),(mode,32),(language,16),(version,24)):
            if not isinstance(value,str) or len(value)>limit:
                raise SocialError("Invalid profile field")
        reason=inspect_profile(bio,mode,language,version)
        if reason:
            self.record_violation(user,reason)
            raise SocialError("Profile rejected")
        # No public free-text profile until moderation and age protections exist.
        if bio or discoverable:
            raise SocialError("Public profiles are disabled in development")
        with self.db() as db:
            db.execute("UPDATE accounts SET discoverable=?,bio=?,mode=?,language=?,version=? WHERE id=?",(int(discoverable),bio,mode,language,version,user))

    def search(self,user,query=""):
        if not isinstance(query,str) or len(query)>32:
            raise SocialError("Invalid query")
        with self.db() as db:
            rows=db.execute("""SELECT id,nick,mode,language,version FROM accounts
                WHERE discoverable=1 AND id<>? AND instr(lower(nick),lower(?))>0
                AND NOT EXISTS(SELECT 1 FROM blocks WHERE (sender=? AND recipient=accounts.id) OR (recipient=? AND sender=accounts.id))
                ORDER BY nick LIMIT 30""",(user,query,user,user)).fetchall()
            return [dict(row) for row in rows]

    def block(self,user,target):
        if user==target:
            raise SocialError("Invalid target")
        with self.db() as db:
            db.execute("INSERT OR IGNORE INTO blocks VALUES(?,?)",(user,target))
            db.execute("DELETE FROM likes WHERE (sender=? AND recipient=?) OR (sender=? AND recipient=?)",(user,target,target,user))
            db.execute("""DELETE FROM party_invites WHERE
                (user_id=? AND party IN (SELECT id FROM parties WHERE owner=?))
                OR (user_id=? AND party IN (SELECT id FROM parties WHERE owner=?))""",(user,target,target,user))
            # The blocker leaves any shared party, unless they own it; in that case remove the blocked member.
            db.execute("""DELETE FROM party_members WHERE user_id=? AND party IN (
                SELECT p.id FROM parties p JOIN party_members m ON m.party=p.id
                WHERE m.user_id=? AND p.owner<>?)""",(user,target,user))
            db.execute("""DELETE FROM party_members WHERE user_id=? AND party IN (
                SELECT id FROM parties WHERE owner=?)""",(target,user))

    def report(self,user,target,reason):
        if user==target or reason not in {"spam","harassment","unsafe_contact","impersonation","other"}:
            raise SocialError("Invalid report")
        with self.db() as db:
            db.execute("INSERT OR IGNORE INTO reports(reporter,target,reason,created) VALUES(?,?,?,?)",(user,target,reason,int(time.time())))

    def own_profile(self,user):
        with self.db() as db:
            row=db.execute("SELECT id,nick,discoverable,bio,mode,language,version FROM accounts WHERE id=?",(user,)).fetchone()
            if not row:
                raise SocialError("Unauthorized")
            return dict(row)

    def notifications(self,user):
        with self.db() as db:
            return [dict(row) for row in db.execute("SELECT id,kind,created,seen FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT 50",(user,))]

    def mark_seen(self,user,notification):
        with self.db() as db:
            db.execute("UPDATE notifications SET seen=1 WHERE id=? AND user_id=?",(notification,user))

    def friends(self,user):
        with self.db() as db:
            return [dict(row) for row in db.execute("""
                SELECT a.id,a.nick FROM accounts a
                JOIN likes l ON l.recipient=a.id AND l.sender=?
                JOIN likes r ON r.sender=a.id AND r.recipient=?
                WHERE NOT EXISTS(SELECT 1 FROM blocks b WHERE
                    (b.sender=? AND b.recipient=a.id) OR (b.recipient=? AND b.sender=a.id))
                ORDER BY a.nick LIMIT 100
            """,(user,user,user,user))]

    def request_friend(self,user,target):
        # Public discovery remains disabled; no unsolicited contact.
        if user==target or type(target) is not int:
            raise SocialError("Invalid target")
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT discoverable FROM accounts WHERE id=?",(target,)).fetchone()
            if not row or not row["discoverable"]:
                raise SocialError("Player unavailable")
            if db.execute("SELECT 1 FROM blocks WHERE (sender=? AND recipient=?) OR (sender=? AND recipient=?)",(user,target,target,user)).fetchone():
                raise SocialError("Player unavailable")
            inserted=db.execute("INSERT OR IGNORE INTO likes VALUES(?,?)",(user,target)).rowcount
            mutual=bool(db.execute("SELECT 1 FROM likes WHERE sender=? AND recipient=?",(target,user)).fetchone())
            if inserted and mutual:
                db.executemany("INSERT INTO notifications(user_id,kind,created) VALUES(?,?,?)",[(user,"friend_match",int(time.time())),(target,"friend_match",int(time.time()))])
            return mutual

    def remove_friend(self,user,target):
        with self.db() as db:
            db.execute("DELETE FROM likes WHERE (sender=? AND recipient=?) OR (sender=? AND recipient=?)",(user,target,target,user))
            db.execute("""DELETE FROM party_invites WHERE
                (user_id=? AND party IN (SELECT id FROM parties WHERE owner=?))
                OR (user_id=? AND party IN (SELECT id FROM parties WHERE owner=?))""",(user,target,target,user))

    def _friends(self,db,user,target):
        return bool(db.execute("""SELECT 1 FROM likes a JOIN likes b ON a.sender=b.recipient AND a.recipient=b.sender
            WHERE a.sender=? AND a.recipient=? AND NOT EXISTS(SELECT 1 FROM blocks WHERE
            (sender=? AND recipient=?) OR (sender=? AND recipient=?))""",(user,target,user,target,target,user)).fetchone())

    def send_message(self,user,target,phrase):
        # Preset gaming phrases only until free text moderation is ready.
        reason=inspect_message(phrase)
        if reason:
            self.record_violation(user,reason)
            raise SocialError("Unsupported message")
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            if not self._friends(db,user,target):
                raise SocialError("Player unavailable")
            now=int(time.time())
            if db.execute("SELECT 1 FROM moderation_events WHERE user_id=? AND muted_until>? AND NOT EXISTS(SELECT 1 FROM appeals a WHERE a.event_id=moderation_events.id AND a.status='accepted')",(user,now)).fetchone():
                raise SocialError("Temporarily muted")
            if db.execute("SELECT COUNT(*) FROM messages WHERE sender=? AND created>?",(user,now-60)).fetchone()[0]>=10:
                self._record_event(db,user,"spam",now)
                db.commit()
                raise SocialError("Message limit reached")
            db.execute("INSERT INTO messages(sender,recipient,phrase,created) VALUES(?,?,?,?)",(user,target,phrase,now))
            db.execute("INSERT INTO notifications(user_id,kind,created) VALUES(?,?,?)",(target,"message",now))

    def messages(self,user,target):
        with self.db() as db:
            if not self._friends(db,user,target):
                raise SocialError("Player unavailable")
            return [dict(r) for r in db.execute("""SELECT id,sender,recipient,phrase,created FROM messages
                WHERE (sender=? AND recipient=?) OR (sender=? AND recipient=?) ORDER BY id DESC LIMIT 50""",(user,target,target,user))]

    def create_party(self,user,mode):
        if mode not in ("survival","creative","rpg","pvp"):
            raise SocialError("Invalid game mode")
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM parties WHERE owner=?",(user,)).fetchone():
                raise SocialError("Party already exists")
            party=db.execute("INSERT INTO parties(owner,mode) VALUES(?,?)",(user,mode)).lastrowid
            db.execute("INSERT INTO party_members VALUES(?,?)",(party,user))
            return party

    def invite_party(self,user,party,target):
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM parties WHERE id=? AND owner=?",(party,user)).fetchone() or not self._friends(db,user,target):
                raise SocialError("Party unavailable")
            if db.execute("SELECT COUNT(*) FROM party_invites WHERE party=?",(party,)).fetchone()[0]>=8:
                raise SocialError("Invite limit reached")
            if db.execute("SELECT 1 FROM party_members WHERE party=? AND user_id=?",(party,target)).fetchone():
                return
            if db.execute("INSERT OR IGNORE INTO party_invites VALUES(?,?)",(party,target)).rowcount:
                db.execute("INSERT INTO notifications(user_id,kind,created) VALUES(?,?,?)",(target,"party_invite",int(time.time())))

    def join_party(self,user,party):
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT owner FROM parties WHERE id=?",(party,)).fetchone()
            if not row or not db.execute("SELECT 1 FROM party_invites WHERE party=? AND user_id=?",(party,user)).fetchone() or not self._friends(db,user,row["owner"]):
                raise SocialError("Party unavailable")
            members=[r[0] for r in db.execute("SELECT user_id FROM party_members WHERE party=?",(party,))]
            if len(members)>=8 or any(db.execute("SELECT 1 FROM blocks WHERE (sender=? AND recipient=?) OR (sender=? AND recipient=?)",(user,m,m,user)).fetchone() for m in members):
                raise SocialError("Party unavailable")
            db.execute("INSERT OR IGNORE INTO party_members VALUES(?,?)",(party,user))
            db.execute("DELETE FROM party_invites WHERE party=? AND user_id=?",(party,user))

    def leave_party(self,user,party):
        with self.db() as db:
            db.execute("DELETE FROM parties WHERE id=? AND owner=?",(party,user))
            db.execute("DELETE FROM party_members WHERE party=? AND user_id=?",(party,user))

    def parties(self,user):
        with self.db() as db:
            return [dict(r) for r in db.execute("SELECT p.id,p.mode FROM parties p JOIN party_members m ON p.id=m.party WHERE m.user_id=?",(user,))]

    def invitations(self,user):
        with self.db() as db:
            return [dict(r) for r in db.execute("""SELECT p.id,p.mode FROM parties p JOIN party_invites i ON p.id=i.party
                WHERE i.user_id=? AND NOT EXISTS(SELECT 1 FROM blocks b WHERE
                (b.sender=? AND b.recipient=p.owner) OR (b.recipient=? AND b.sender=p.owner))
                ORDER BY p.id LIMIT 50""",(user,user,user))]

    def decline_invitation(self,user,party):
        with self.db() as db:
            db.execute("DELETE FROM party_invites WHERE party=? AND user_id=?",(party,user))

    def _require_moderator(self,db,user):
        if not db.execute("SELECT 1 FROM moderators WHERE user_id=?",(user,)).fetchone():
            raise SocialError("Forbidden")

    def moderation_queue(self,user):
        with self.db() as db:
            self._require_moderator(db,user)
            return [dict(r) for r in db.execute("""SELECT r.id,r.reporter,r.target,r.reason,r.created FROM reports r
                LEFT JOIN report_reviews v ON v.report_id=r.id WHERE v.report_id IS NULL AND r.reporter<>? AND r.target<>? ORDER BY r.id LIMIT 100""",(user,user))]

    def review_report(self,user,report_id,decision):
        # Review is an audited disposition only, not an automatic account sanction.
        if type(report_id) is not int or decision not in ("dismissed","escalated"):
            raise SocialError("Invalid review")
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            self._require_moderator(db,user)
            if not db.execute("SELECT 1 FROM reports WHERE id=? AND reporter<>? AND target<>?",(report_id,user,user)).fetchone():
                raise SocialError("Report unavailable")
            if not db.execute("INSERT OR IGNORE INTO report_reviews VALUES(?,?,?,?)",(report_id,user,decision,int(time.time()))).rowcount:
                raise SocialError("Report already reviewed")

    def _record_event(self,db,user,reason,now):
        # Only measured spam causes temporary restrictions; classifier flags are not proof.
        if db.execute("SELECT 1 FROM moderation_events WHERE user_id=? AND reason=? AND created>? ",(user,reason,now-60)).fetchone():
            return
        duration=0
        if reason=="spam":
            count=db.execute("SELECT COUNT(*) FROM moderation_events WHERE user_id=? AND reason='spam' AND created>?",(user,now-86400)).fetchone()[0]
            duration=900 if count else 0
        db.execute("INSERT INTO moderation_events(user_id,reason,created,muted_until) VALUES(?,?,?,?)",(user,reason,now,now+duration if duration else 0))
        db.execute("INSERT INTO notifications(user_id,kind,created) VALUES(?,?,?)",(user,"moderation_mute" if duration else "moderation_warning",now))

    def record_violation(self,user,reason):
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            self._record_event(db,user,reason,int(time.time()))

    def moderation_history(self,user):
        with self.db() as db:
            return [dict(r) for r in db.execute("""SELECT e.id,e.reason,e.created,e.muted_until,a.status AS appeal_status
                FROM moderation_events e LEFT JOIN appeals a ON a.event_id=e.id
                WHERE e.user_id=? ORDER BY e.id DESC LIMIT 100""",(user,))]

    def appeal(self,user,event):
        if type(event) is not int:
            raise SocialError("Invalid event")
        with self.db() as db:
            if not db.execute("SELECT 1 FROM moderation_events WHERE id=? AND user_id=?",(event,user)).fetchone():
                raise SocialError("Event unavailable")
            db.execute("INSERT OR IGNORE INTO appeals(event_id,created) VALUES(?,?)",(event,int(time.time())))

    def pending_appeals(self,user):
        with self.db() as db:
            self._require_moderator(db,user)
            return [dict(r) for r in db.execute("""SELECT a.event_id,e.user_id,e.reason,e.created,e.muted_until
                FROM appeals a JOIN moderation_events e ON e.id=a.event_id
                WHERE a.status='pending' ORDER BY a.created LIMIT 100""")]

    def review_appeal(self,user,event,decision):
        if type(event) is not int or decision not in ("accepted","rejected"):
            raise SocialError("Invalid decision")
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            self._require_moderator(db,user)
            row=db.execute("""SELECT e.user_id FROM appeals a JOIN moderation_events e ON e.id=a.event_id
                WHERE a.event_id=? AND a.status='pending'""",(event,)).fetchone()
            if not row or row["user_id"]==user:
                raise SocialError("Appeal unavailable")
            now=int(time.time())
            db.execute("UPDATE appeals SET status=? WHERE event_id=?",(decision,event))
            db.execute("INSERT INTO appeal_reviews VALUES(?,?,?,?)",(event,user,decision,now))
            db.execute("INSERT INTO notifications(user_id,kind,created) VALUES(?,?,?)",(row["user_id"],"appeal_"+decision,now))
