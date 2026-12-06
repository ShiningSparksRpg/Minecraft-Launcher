"""Smoke test of the actual Tk window, with a controlled API response."""
import unittest
import time
import threading
from unittest.mock import patch
import customtkinter as ctk
from sparkyfriends_ui import FriendsWindow

class FriendsGuiSmoke(unittest.TestCase):
    def close_root(self,root):
        # The test owns the entire Tcl interpreter; cancel library timers before teardown.
        for callback in root.tk.splitlist(root.tk.call("after","info")):
            root.after_cancel(callback)
        root.destroy()

    def drain(self,root,window):
        deadline=time.monotonic()+5
        while window.busy and time.monotonic()<deadline:
            root.update()
            time.sleep(.01)
        self.assertFalse(window.busy)

    def test_slow_request_keeps_event_loop_responsive(self):
        root=ctk.CTk()
        root.withdraw()
        window=FriendsWindow(root)
        release=threading.Event()
        started=threading.Event()
        received=[]
        ticks=[]
        main_thread=threading.get_ident()
        def slow(path,data=None):
            started.set()
            if not release.wait(5):
                raise RuntimeError("test timeout")
            return {"data":"ok"}
        try:
            with patch.object(window,"api",side_effect=slow) as api:
                window.request_async("/health",None,lambda result:received.append((result,threading.get_ident())))
                self.assertTrue(started.wait(1))
                window.request_async("/health",None,lambda result:None)
                root.after(20,lambda:ticks.append(True))
                deadline=time.monotonic()+1
                while not ticks and time.monotonic()<deadline:
                    root.update()
                    time.sleep(.01)
                self.assertTrue(ticks)
                self.assertTrue(window.busy)
                release.set()
                self.drain(root,window)
                self.assertEqual(api.call_count,1)
                self.assertEqual(received,[({"data":"ok"},main_thread)])
        finally:
            release.set()
            window.destroy()
            self.close_root(root)

    def test_expired_session_returns_to_login(self):
        from urllib.error import HTTPError
        root=ctk.CTk()
        root.withdraw()
        window=FriendsWindow(root)
        try:
            window.token="synthetic-expired-token"
            with patch.object(window,"api",side_effect=HTTPError(
                    "http://127.0.0.1/me",401,"Unauthorized",{},None)):
                window.request_async("/me",None,lambda result:self.fail("Unexpected success"))
                self.drain(root,window)
                self.assertIsNone(window.token)
                self.assertIn("Сессия завершена",window.status.cget("text"))
        finally:
            window.destroy()
            self.close_root(root)

    def test_window_and_cards(self):
        root=ctk.CTk()
        root.withdraw()
        window=None
        try:
            window=FriendsWindow(root)
            root.update()
            self.assertEqual(window.title(),"SparkyFriends")
            responses={"/me":{"data":{"nick":"TestFox"}},"/friends":{"data":[{"id":2,"nick":"IceWolf"}]},"/messages?target=2":{"data":[{"sender":2,"phrase":"hello"}]},"/moderation/reports":{"data":[{"id":1,"reason":"spam","target":2}]}}
            with patch.object(window,"api",side_effect=lambda path,data=None: responses[path]):
                window.dashboard()
                self.drain(root,window)
                window.friends()
                self.drain(root,window)
                self.assertGreater(len(window.cards.winfo_children()),0)
                window.chat(2)
                self.drain(root,window)
                window.moderation()
                self.drain(root,window)
                self.assertGreater(len(window.cards.winfo_children()),0)
        finally:
            if window is not None:
                window.destroy()
            self.close_root(root)

if __name__=="__main__":
    unittest.main()
