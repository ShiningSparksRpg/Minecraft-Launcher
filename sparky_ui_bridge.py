"""Short-lived authenticated loopback bridge: only open the launcher Friends tab."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import secrets
import threading
import time


class FriendsBridge:
    def __init__(self, open_friends):
        self.token = secrets.token_urlsafe(32)
        self.last = 0.0
        self.closed = False
        bridge = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def setup(self):
                super().setup()
                self.connection.settimeout(2)

            def do_POST(self):
                if (self.path != "/friends" or self.headers.get("Content-Length", "0") != "0"
                        or self.headers.get("Transfer-Encoding") is not None
                        or not secrets.compare_digest(
                            self.headers.get("Authorization", "").encode("utf-8"),
                            ("Bearer " + bridge.token).encode("ascii"))):
                    self.send_error(403)
                    return
                now = time.monotonic()
                if now - bridge.last < 1:
                    self.send_error(429)
                    return
                bridge.last = now
                open_friends()
                self.send_response(204)
                self.end_headers()

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       kwargs={"poll_interval": .1}, daemon=True)
        self.thread.start()

    def environment(self):
        return {"SPARKY_FRIENDS_PORT": str(self.server.server_port),
                "SPARKY_FRIENDS_TOKEN": self.token}

    def close(self):
        if not self.closed:
            self.closed = True
            self.server.shutdown()
            self.server.server_close()
            self.thread.join()
