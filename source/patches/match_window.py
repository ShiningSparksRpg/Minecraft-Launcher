"""Local renderer of the shared Match site. Never forwards browser cookies."""
import json
from concurrent.futures import ThreadPoolExecutor
import re
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from config import resource_path
from sparky_identity import ProjectError, SessionEnded

ASSETS = {"match.html", *("assets/" + name for name in (
    "sparky-sparkles.svg sparky-avatar-144.png sparky-tokens.css sparky-v3.css sparky-v31.css "
    "sparky-guest.css sparky-geometry.css sparky-match.css sparky-v3.js sparky-match.js "
    "sparky-notifications.js sparky-notifications.css sparky-social-badge.js "
    "sparky-project-backdrop.webp v31/sparky-poses.webp"
).split())}
TYPES = {".css": "text/css", ".js": "text/javascript", ".html": "text/html",
         ".svg": "image/svg+xml", ".png": "image/png", ".webp": "image/webp"}
ROUTES = {
    "GET": r"(?:match/v2/(?:players|teams|profile|invites|games)|notifications|profile/appearance)",
    "POST": r"(?:match/v2/(?:teams|profile|mark|privacy|invites|games)|friends/request|friends/v4/reports/[1-9]\d{0,19}|chats)",
    "PUT": r"(?:friends/preferences|friends/blocks/[1-9]\d{0,19})"
}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def log_request(self, code="-", size="-"):
        audit = getattr(self.server.window, "qa_log", None)
        if audit is not None and self.path in ("/launch", "/match.html", "/match-bootstrap.js"):
            audit.append((self.path, code, self.headers.get("Origin") == "http://" + self.server.window.host))

    def reply(self, status, value, mime="application/json"):
        body = value if isinstance(value, bytes) else json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def serve(self):
        window = self.server.window
        if self.headers.get("Host") != window.host or not window.active():
            return self.reply(403, {})
        parts = urlsplit(self.path)
        if parts.netloc or parts.scheme or len(self.path) > 1024:
            return self.reply(400, {})
        name = parts.path[1:]
        if self.command == "GET" and (name in ASSETS | {"match-bootstrap.js"} or re.fullmatch(r"assets/v31/icon-[a-zA-Z0-9_-]+[.]svg", name)):
            if name == "match-bootstrap.js":
                return self.reply(200, window.bootstrap, TYPES[".js"])
            asset = window.assets / name
            if not asset.is_file():
                return self.reply(404, {})
            body = asset.read_bytes()
            if name == "match.html":
                body = body.replace(b'<head>', b'<head><script src="/match-bootstrap.js"></script>')
                body = body.replace(b'<script defer src="/sparky-analytics.js"></script>', b'')
                body = body.replace(b'<script defer src="/assets/sparky-guest.js"></script>', b'')
            return self.reply(200, body, TYPES[asset.suffix])
        if name == "launch" and self.command == "POST" and self.headers.get("Origin") == "http://" + window.host:
            with window.lock:
                if window.ticket and time.monotonic() < window.ticket_deadline and secrets.compare_digest(self.headers.get("X-Sparky-Launch", "").encode(), window.ticket.encode()):
                    window.ticket = None
                    return self.reply(200, {"key": window.key})
            return self.reply(403, {})
        if not secrets.compare_digest(self.headers.get("X-Sparky-Window", "").encode(), window.key.encode()):
            return self.reply(403, {})
        if self.command != "GET" and self.headers.get("Origin") != "http://" + window.host:
            return self.reply(403, {})
        if name == "api/me" and self.command == "GET":
            return self.reply(200, {"success": True, "user": window.user})
        if not re.fullmatch("api/project/" + ROUTES[self.command], name):
            return self.reply(404, {})
        options = {}
        if self.command != "GET":
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 8192 or self.headers.get_content_type() != "application/json":
                    return self.reply(400, {})
                data = json.loads(self.rfile.read(size))
                if not isinstance(data, dict):
                    return self.reply(400, {})
                options["json"] = data
            except (ValueError, RecursionError):
                return self.reply(400, {})
        try:
            with window.lock:
                if not window.active():
                    return self.reply(401, {})
                result = window.client._request(self.command, self.path, **options)
            if not window.active():
                return self.reply(401, {})
            if name == "api/project/chats" and re.fullmatch(r"[a-f0-9-]{36}", str(result.get("id", ""))):
                result["launcherChat"] = True
            return self.reply(200, result)
        except SessionEnded:
            return self.reply(401, {})
        except ProjectError as err:
            return self.reply(getattr(err, "status", 503), {"success": False, "message": str(err)})

    do_GET = do_POST = do_PUT = serve


class LocalServer(HTTPServer):
    request_queue_size = 64

    def process_request(self, request, address):
        if not self.capacity.acquire(blocking=False):
            self.shutdown_request(request)
            return
        work = self.pool.submit(super().process_request, request, address)
        work.add_done_callback(lambda _: self.capacity.release())

    def get_request(self):
        sock, addr = super().get_request()
        sock.settimeout(3)
        return sock, addr


class MatchWindow:
    def __init__(self, social, theme, assets=None):
        self.client, self.cancel, self.lock = social.client, social.cancel, social.session_lock
        self.user = {"id": social.account.id, "username": social.account.username}
        self.assets = Path(assets or resource_path("assets/match"))
        self.bootstrap = Path(resource_path("assets/match-bootstrap.js")).read_bytes().replace(
            b"THEME_FROM_LAUNCHER", b"dark" if theme == "dark" else b"light")
        self.ticket_deadline = time.monotonic() + 30
        self.ticket = secrets.token_urlsafe(32)
        self.key = secrets.token_urlsafe(32)
        self.stop = threading.Event()
        self.deadline = time.monotonic() + 1800
        self.server = LocalServer(("127.0.0.1", 0), Handler)
        self.server.timeout = 0.5
        self.server.capacity = threading.BoundedSemaphore(32)
        self.server.window = self
        self.host = "127.0.0.1:" + str(self.server.server_port)

    def active(self):
        return not self.stop.is_set() and not self.cancel.is_set() and time.monotonic() < self.deadline and bool(
            self.client.account and self.client.account.id == self.user["id"])

    def serve(self):
        with self.server, ThreadPoolExecutor(max_workers=8) as pool:
            self.server.pool = pool
            while self.active():
                self.server.handle_request()

    def open(self, render):
        if not (self.assets / "match.html").is_file():
            self.server.server_close()
            return False
        threading.Thread(target=self.serve, name="sparky-match", daemon=True).start()
        try:
            if render("http://" + self.host + "/match.html#" + self.ticket):
                return True
        except (OSError, RuntimeError):
            pass
        self.stop.set()
        return False

