"""Launcher-owned, transient web surface. No JavaScript bridge or shared browser profile."""
import re
import os
import sys
import webbrowser
from urllib.parse import urlsplit



def allowed(url, local=""):
    if not isinstance(url, str) or any(ord(c) <= 32 or c == "\\" for c in url):
        return False
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    return (parts.scheme == "https" and parts.netloc == "sparky-project.online") or bool(
        re.fullmatch(r"127\.0\.0\.1:[1-9][0-9]{0,4}", local)
        and parts.scheme == "http" and parts.netloc == local and parts.path == "/match.html")


def telegram(url):
    return re.fullmatch(r"https://t\.me/SparkyProject_bot/sparkyid\?startapp=[A-Za-z0-9_-]{1,512}", url)


def bootstrap(dark):
    code = "localStorage.setItem('sparky-theme','" + ("dark" if dark else "light") + "')"
    code += """;document.addEventListener('DOMContentLoaded',()=>{
      if(location.pathname==='/project-telegram-login.html'){
        const hide=()=>document.querySelectorAll('.sp3-header,.d31-rail,.sp3-mobile-destinations,.sp3-mobile-nav-space')
          .forEach(el=>el.style.setProperty('display','none','important'));
        hide();
        new MutationObserver(hide).observe(document.body,{childList:true});
        return;
      }
      const css=document.createElement('style');
      css.textContent=`
      .sp3-header,.d31-rail,.sp3-mobile-destinations,.sp3-mobile-nav-space{display:none!important}
      html body.design-v31{padding:0!important;margin:0!important}
      html body.match-page main{padding:0!important;margin:0 auto!important;width:100%!important}
      html body.match-page .match-hub{margin:0 auto!important;padding:0!important;width:min(100%,760px)!important;background:none!important;border:none!important}
      html body.match-page .match-hub h1{font-size:clamp(17px,4vh,24px)!important;margin:0 0 2vh!important}
      html body.match-page .match-hub nav{gap:clamp(5px,1.8vh,14px)!important}
      html body.match-page .match-hub nav a{padding:2px!important;min-height:clamp(64px,28vh,139px)!important;gap:1vh!important;border:1px solid var(--line)!important;border-radius:12px!important;font-size:clamp(12px,3.8vh,17px)!important;background:var(--hub)!important}
      html body.match-page .match-hub nav svg{width:clamp(20px,8vh,37px)!important;height:clamp(20px,8vh,37px)!important}
      html body.match-page .match-hub nav span{min-height:0!important}
      `;
      document.head.append(css);
    },{once:true})"""
    return code


class QtSurface:
    def __init__(self, host):
        if sys.platform.startswith("linux"):
            os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
        from PySide6.QtCore import Qt, QUrl, QCoreApplication, QEvent
        from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings, QWebEngineScript
        from PySide6.QtWebEngineWidgets import QWebEngineView
        from PySide6.QtWidgets import QApplication
        self.host = host
        self.local = ""
        self.timer = None
        self.qt = QApplication.instance() or QApplication(["SparkyLauncher"])
        self.qt.setQuitOnLastWindowClosed(False)
        self.flush = lambda: QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.url = QUrl
        self.script = QWebEngineScript
        self.view = QWebEngineView()
        self.view.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.profile = QWebEngineProfile(self.view)
        self.profile.downloadRequested.connect(lambda download: download.cancel())
        surface = self

        class Page(QWebEnginePage):
            def acceptNavigationRequest(self, url, kind, main):
                return allowed(url.toString(), surface.local)

            def chooseFiles(self, *args):
                return []

            def javaScriptConsoleMessage(self, *args):
                pass

        self.page = Page(self.profile, self.profile)
        self.view.setPage(self.page)
        self.page.newWindowRequested.connect(self.popup)
        self.page.settings().setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, False)
        host.update_idletasks()
        self.view.show()
        self.attach()
        self.tick()

    def attach(self):
        self.handle = self.view.windowHandle()
        host = self.host
        if sys.platform == "win32":
            import ctypes
            from ctypes.wintypes import HWND
            user = ctypes.windll.user32
            hwnd = HWND(int(self.view.winId()))
            if user.GetParent(hwnd) == host.winfo_id():
                return
            style = user.GetWindowLongW(hwnd, -16)
            user.SetWindowLongW(hwnd, -16, (style & 0x7fffffff) | 0x40000000)
            user.SetParent(hwnd, HWND(host.winfo_id()))
            if user.GetParent(hwnd) != host.winfo_id():
                raise RuntimeError("Cannot embed web surface")
            user.MoveWindow(hwnd, 0, 0, host.winfo_width(), host.winfo_height(), True)
        else:
            from PySide6.QtGui import QWindow
            self.container = QWindow.fromWinId(host.winfo_id())
            if not self.container:
                raise RuntimeError("Native embedding unavailable")
            self.handle.setParent(self.container)

    def popup(self, request):
        target = request.requestedUrl()
        if request.isUserInitiated() and telegram(target.toString()):
            webbrowser.open(target.toString())
        elif request.isUserInitiated() and allowed(target.toString(), self.local):
            self.view.load(target)

    def resize(self, event=None):
        h = self.host
        ratio = self.view.devicePixelRatioF() if sys.platform == "win32" else 1
        w, height = round(h.winfo_width()/ratio), round(h.winfo_height()/ratio)
        self.view.resize(w, height)
        self.view.windowHandle().setGeometry(0, 0, w, height)

    def tick(self):
        self.qt.processEvents()
        self.flush()
        if sys.platform == "win32" and self.view.isVisible():
            self.attach()
        elif sys.platform.startswith("linux") and self.view.isVisible() and self.view.windowHandle().parent() != self.container:
            self.handle = self.view.windowHandle()
            self.handle.setParent(self.container)
            self.resize()
        self.timer = self.host.after(16 if self.view.isVisible() else 120, self.tick)

    def theme(self, dark):
        code = bootstrap(dark)
        script = self.script()
        script.setInjectionPoint(self.script.InjectionPoint.DocumentCreation)
        script.setSourceCode(code)
        self.page.scripts().clear()
        self.page.scripts().insert(script)

    def bind_session(self, cookie):
        from PySide6.QtNetwork import QNetworkCookie
        from PySide6.QtCore import QDateTime
        item = QNetworkCookie(cookie.name.encode("ascii"), cookie.value.encode("ascii"))
        item.setSecure(True)
        item.setHttpOnly(True)
        item.setPath("/")
        item.setSameSitePolicy(QNetworkCookie.SameSite.Lax)
        item.setExpirationDate(QDateTime.fromSecsSinceEpoch(cookie.expires))
        self.profile.cookieStore().setCookie(item, self.url("https://sparky-project.online/"))

    def load(self, url, local, dark):
        if not allowed(url, local):
            raise ValueError("Invalid launcher destination")
        self.local = local
        self.theme(dark)
        self.view.show()
        self.resize()
        self.view.load(self.url(url))

    def close(self):
        self.host.after_cancel(self.timer)
        self.view.stop()
        self.view.hide()
        self.page.deleteLater()
        self.flush()
        self.view.deleteLater()
        self.flush()


class MacSurface:
    """Host a native WKWebView in Tk's NSWindow without another event loop."""
    def __init__(self, host):
        from AppKit import NSApp
        from Foundation import NSURL, NSURLRequest
        from WebKit import WKWebView, WKWebViewConfiguration, WKWebsiteDataStore, WKUserScript
        self.host = host
        self.local = ""
        self.view = self
        self.url = NSURL.URLWithString_
        self.request = NSURLRequest.requestWithURL_
        self.script = WKUserScript
        host.update_idletasks()
        top = host.winfo_toplevel()
        windows = [w for w in NSApp().windows() if w.title() == top.title() and w.isVisible()]
        if len(windows) != 1:
            raise RuntimeError("Cannot identify launcher window")
        self.container = windows[0].contentView()
        config = WKWebViewConfiguration.alloc().init()
        config.setWebsiteDataStore_(WKWebsiteDataStore.nonPersistentDataStore())
        self.controller = config.userContentController()
        self.native = WKWebView.alloc().initWithFrame_configuration_(((0, 0), (1, 1)), config)
        self.delegate = mac_delegate().alloc().init()
        self.native.setNavigationDelegate_(self.delegate)
        self.container.addSubview_(self.native)
        self.resize()
        self.timer = host.after(20, self.pump)

    def pump(self):
        # Tk update() does not drain all WKWebView run-loop sources.
        from Foundation import NSRunLoop, NSDate, NSDefaultRunLoopMode
        NSRunLoop.currentRunLoop().runMode_beforeDate_(NSDefaultRunLoopMode, NSDate.dateWithTimeIntervalSinceNow_(0.001))
        self.timer = self.host.after(20, self.pump)

    def resize(self, event=None):
        h = self.host
        top = h.winfo_toplevel()
        w, height = h.winfo_width(), h.winfo_height()
        x, y = h.winfo_rootx()-top.winfo_rootx(), h.winfo_rooty()-top.winfo_rooty()
        if not self.container.isFlipped():
            y = self.container.bounds().size.height - y - height
        self.native.setFrame_(((x, y), (w, height)))

    def theme(self, dark):
        self.controller.removeAllUserScripts()
        self.controller.addUserScript_(self.script.alloc().initWithSource_injectionTime_forMainFrameOnly_(
            bootstrap(dark), 0, True))

    def load(self, url, local, dark):
        if not allowed(url, local):
            raise ValueError("Invalid launcher destination")
        self.local = local
        self.theme(dark)
        self.resize()
        self.delegate.setLocalHost_(local)
        self.delegate.setReady_(False)
        self.native.setHidden_(False)
        self.native.loadRequest_(self.request(self.url(url)))

    def hide(self):
        self.native.setHidden_(True)

    def reload(self):
        self.native.reload()

    def close(self):
        self.host.after_cancel(self.timer)
        self.native.setNavigationDelegate_(None)
        self.native.stopLoading()
        self.native.removeFromSuperview()
        self.controller.removeAllUserScripts()


def mac_delegate():
    import ctypes
    import objc
    from config import resource_path
    ctypes.CDLL(resource_path("SparkyNavigation.dylib"))
    return objc.lookUpClass("SparkyNavigationDelegate")


class WindowsSurface:
    def __init__(self, host):
        import subprocess
        import queue
        import threading
        from config import resource_path
        self.host = host
        self.view = self
        self.visible = False
        self.hwnd = self.count = None
        self.local = ""
        self.inbox = queue.SimpleQueue()
        self.outbox = queue.SimpleQueue()
        host.update_idletasks()
        import os
        import tempfile
        # A previous version may still own its browser process during an upgrade.
        self._data = tempfile.TemporaryDirectory(prefix="sparky-view-", ignore_cleanup_errors=True)
        self.proc = subprocess.Popen([resource_path("winview/SparkyPane.exe")],
            env={**os.environ, "WEBVIEW2_USER_DATA_FOLDER": self._data.name},
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW, text=True, encoding="utf-8")
        self.outbox.put(str(host.winfo_id()))

        def send():
            try:
                while True:
                    line = self.outbox.get()
                    self.proc.stdin.write(line + "\n")
                    self.proc.stdin.flush()
                    if line == "exit":
                        break
            except OSError:
                pass
            finally:
                try:
                    self.proc.stdin.close()
                except OSError:
                    pass

        def read():
            with self.proc.stdout:
                for line in self.proc.stdout:
                    self.inbox.put(line.strip())

        threading.Thread(target=send, daemon=True).start()
        threading.Thread(target=read, daemon=True).start()
        self.timer = host.after(50, self.tick)

    def tick(self):
        failed = self.proc.poll() is not None
        while not self.inbox.empty():
            kind, _, value = self.inbox.get().partition(" ")
            if kind == "window":
                self.hwnd = int(value)
            elif kind == "ready":
                self.count = int(value) if value.isdecimal() else 0
            elif kind == "telegram" and self.visible and telegram(value):
                webbrowser.open(value)
            elif kind in ("error", "failed"):
                failed = True
        self.timer = self.host.after(80, self.tick) if self.proc.poll() is None else None
        if failed and self.visible:
            from tkinter import messagebox
            self.hide()
            messagebox.showwarning("Sparky Launcher", "Страница не загрузилась. Проверьте подключение и наличие Microsoft Edge WebView2 Runtime.")

    def resize(self, event=None):
        if self.visible:
            self.outbox.put("size")

    def bind_session(self, cookie):
        # Private stdin pipe only. No cookie in navigation, script, command line or logs.
        self.outbox.put(f"session {cookie.expires} {cookie.value}")

    def theme(self, dark):
        import base64
        self.script = base64.b64encode(bootstrap(dark).encode()).decode()

    def load(self, url, local, dark):
        if not allowed(url, local) or self.proc.poll() is not None:
            raise RuntimeError("Cannot open embedded page")
        self.count = None
        self.visible = True
        self.local = local
        self.theme(dark)
        self.outbox.put(f"{local} {url} {self.script}")

    def hide(self):
        self.visible = False
        self.outbox.put("hide")

    def reload(self):
        self.outbox.put(f"{self.local} reload {self.script}")

    def close(self):
        import subprocess
        if self.timer:
            self.host.after_cancel(self.timer)
        self.outbox.put("exit")
        try:
            self.proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.proc.terminate()
            self.proc.wait(timeout=2)
        finally:
            self._data.cleanup()


def Surface(host):
    if sys.platform == "win32":
        return WindowsSurface(host)
    return MacSurface(host) if sys.platform == "darwin" else QtSurface(host)
