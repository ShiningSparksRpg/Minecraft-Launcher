"""Exercise the actual Match HTTP bootstrap and native embedding without signing in."""
import sys
import time
import threading
import tkinter as tk
from types import SimpleNamespace
from unittest.mock import Mock, patch

from launcher_surface import Surface
from match_window import MatchWindow


def check():
    root = tk.Tk()
    root.title("Sparky QA")
    root.geometry("1000x700")
    frame = tk.Frame(root)
    frame.place(x=212, y=80, width=740, height=540)
    root.update()
    social = SimpleNamespace(account=SimpleNamespace(id=1, username="LocalQA"),
                             cancel=threading.Event(), session_lock=threading.Lock())
    social.client = SimpleNamespace(account=social.account, _request=Mock(return_value={}))
    surface = Surface(frame)
    if sys.platform in ("win32", "linux"):
        surface.bind_session(SimpleNamespace(name="minecraft_monitor.sid",
            value="s%3A" + "a" * 32 + "." + "b" * 43, expires=int(time.time()) + 60))

    def wait_for(done):
        end = time.monotonic() + 30
        while not done() and time.monotonic() < end:
            root.update()
            time.sleep(.01)
        if not done() and sys.platform == "darwin":
            print("WebKit load", surface.native.isLoading(), surface.native.estimatedProgress(), "ready", surface.delegate.ready(), "ticket redeemed", window.ticket is None, window.qa_log, flush=True)
        assert done(), "Embedded view timed out"

    try:
        for mode in ("light", "dark"):
            window = MatchWindow(social, mode)
            window.qa_log = []
            loaded = []
            if sys.platform not in ("darwin", "win32"):
                connection = surface.view.loadFinished.connect(loaded.append)
            try:
                def show(url):
                    surface.load(url, window.host, mode == "dark")
                    return True
                with patch("webbrowser.open", side_effect=AssertionError):
                    assert window.open(show)
                    if sys.platform == "win32":
                        wait_for(lambda: surface.count is not None and window.ticket is None)
                    elif sys.platform == "darwin":
                        wait_for(lambda: surface.delegate.ready() and window.ticket is None)
                    else:
                        wait_for(lambda: loaded and window.ticket is None)
                        assert loaded[-1]
                    menu = []
                    query = "document.querySelectorAll('.match-hub nav a').length"
                    if sys.platform == "win32":
                        menu.append(surface.count)
                    elif sys.platform == "darwin":
                        surface.native.evaluateJavaScript_completionHandler_(query, lambda value, error: menu.append(value))
                    else:
                        surface.page.runJavaScript(query, 0, menu.append)
                    wait_for(lambda: menu)
                    assert menu[0] >= 9
                    if sys.platform == "win32":
                        import ctypes
                        user = ctypes.windll.user32
                        assert user.GetParent(surface.hwnd) == frame.winfo_id()
                    elif sys.platform == "darwin":
                        assert surface.native.superview() == surface.container
                    else:
                        assert surface.view.windowHandle().parent() == surface.container
                    surface.view.hide()
                    root.update()
            finally:
                window.stop.set()
                if sys.platform not in ("darwin", "win32"):
                    surface.view.loadFinished.disconnect(connection)
    finally:
        surface.close()
        root.destroy()


if __name__ == "__main__":
    check()
