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
        self.loaded = []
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
        self.delegate.owner = self
        self.native.setNavigationDelegate_(self.delegate)
        self.container.addSubview_(self.native)
        self.resize()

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
        self.native.setHidden_(False)
        self.native.loadRequest_(self.request(self.url(url)))

    def hide(self):
        self.native.setHidden_(True)

    def reload(self):
        self.native.reload()

    def close(self):
        self.native.setNavigationDelegate_(None)
        self.delegate.owner = None
        self.native.stopLoading()
        self.native.removeFromSuperview()
        self.controller.removeAllUserScripts()


def mac_delegate():
    import objc
    from Foundation import NSObject
    try:
        return objc.lookUpClass("SparkyNavigationDelegate")
    except objc.nosuchclass_error:
        pass

    # WebKit's optional delegate method needs explicit block metadata on PyObjC.
    objc.registerMetaDataForSelector(
        b"NSObject", b"webView:decidePolicyForNavigationAction:decisionHandler:",
        {"arguments": {4: {"type": b"@?", "callable": {
            "retval": {"type": b"v"},
            "arguments": {0: {"type": b"^v"}, 1: {"type": objc._C_NSInteger}},
        }}}},
    )
    class SparkyNavigationDelegate(NSObject, protocols=[objc.protocolNamed("WKNavigationDelegate")]):
        def webView_decidePolicyForNavigationAction_decisionHandler_(self, view, action, decide):
            url = str(action.request().URL().absoluteString())
            if allowed(url, self.owner.local):
                if action.targetFrame() is None:
                    decide(0)
                    view.loadRequest_(action.request())
                else:
                    decide(1)
                return
            decide(0)
            if action.navigationType() == 0 and telegram(url):
                webbrowser.open(url)

        def webView_didFinishNavigation_(self, view, navigation):
            self.owner.loaded.append(True)

    return SparkyNavigationDelegate


def Surface(host):
    return MacSurface(host) if sys.platform == "darwin" else QtSurface(host)

