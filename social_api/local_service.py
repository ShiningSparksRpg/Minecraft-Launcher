"""Opt-in local QA service, with no persistent or remote user data."""
import tempfile
import threading
from pathlib import Path
from .store import SocialStore
from .http_api import make_server

class LocalFriendsService:
    def __init__(self):
        self.directory=tempfile.TemporaryDirectory(prefix="sparkyfriends-local-")
        try:
            self.server=make_server(SocialStore(Path(self.directory.name)/"friends.db"))
        except BaseException:
            self.directory.cleanup()
            raise
        self.port=self.server.server_port
        self.thread=threading.Thread(target=self.server.serve_forever,kwargs={"poll_interval":.05},daemon=True)
        self.closed=False
        try:
            self.thread.start()
        except BaseException:
            self.closed=True
            self.server.server_close()
            self.directory.cleanup()
            raise

    def close(self):
        if self.closed:
            return
        self.closed=True
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.directory.cleanup()
