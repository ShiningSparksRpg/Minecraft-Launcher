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

    def test_request_start_failure_does_not_lock_window(self):
        root=ctk.CTk()
        root.withdraw()
        window=FriendsWindow(root)
        try:
            with patch("sparkyfriends_ui.threading.Thread.start",side_effect=RuntimeError("thread unavailable")):
                window.request_async("/health",None,lambda response:self.fail("Unexpected response"))
            self.assertFalse(window.busy)
            self.assertIsNone(window.poll_id)
            self.assertIn("недоступен",window.status.cget("text"))
        finally:
            window.destroy()
            self.close_root(root)

    def test_notification_filter_and_seen_actions(self):
        root=ctk.CTk()
        root.withdraw()
        window=FriendsWindow(root)
        rows=[{"id":1,"kind":"message","seen":False},
              {"id":2,"kind":"friend_match","seen":True}]
        try:
            with patch.object(window,"api",return_value={"data":{"nick":"TestFox"}}):
                window.dashboard()
                self.drain(root,window)
            with patch.object(window,"buttons",wraps=window.buttons) as buttons:
                window.render_notifications(rows)
                self.assertEqual(len(window.cards.winfo_children()),3)
                header_actions=buttons.call_args_list[0].args[1]
                self.assertEqual(header_actions[0][0],"Непрочитанные")
                self.assertEqual(buttons.call_count,2)
                with patch.object(window,"mutate") as mutate:
                    buttons.call_args_list[1].args[1][0][1]()
                    mutate.assert_called_once_with("/notifications/seen",{"id":1},window.notifications)
                header_actions[0][1]()
                self.assertTrue(window.unread_only)
                self.assertEqual(len(window.cards.winfo_children()),2)
                window.render_notifications([{"id":2,"kind":"friend_match","seen":True}])
                self.assertEqual(len(window.cards.winfo_children()),2)
        finally:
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

    def test_local_api_rejects_oversized_or_non_object_response(self):
        from io import BytesIO
        root = ctk.CTk()
        root.withdraw()
        window = FriendsWindow(root)
        try:
            for body in (b"{}" + b" " * 262143, b"[]", b"{bad", bytes([255])):
                with self.subTest(length=len(body)), patch.object(window.opener, "open", return_value=BytesIO(body)):
                    with self.assertRaises(ValueError):
                        window.api("/health")
            with patch.object(window.opener, "open", return_value=BytesIO(b'{"data":"ok"}')):
                self.assertEqual(window.api("/health"), {"data": "ok"})
        finally:
            window.destroy()
            self.close_root(root)

    def test_invalid_api_response_keeps_session_and_releases_ui(self):
        from sparkyfriends_ui import InvalidApiResponse
        root = ctk.CTk()
        root.withdraw()
        window = FriendsWindow(root)
        try:
            window.token = "synthetic-token"
            with patch.object(window, "api", side_effect=InvalidApiResponse("fixture")):
                window.request_async("/health", None, lambda result: self.fail("Unexpected response"))
                self.drain(root, window)
            self.assertEqual(window.token, "synthetic-token")
            self.assertIn("Некорректный ответ", window.status.cget("text"))
        finally:
            window.destroy()
            self.close_root(root)

    def test_api_rejects_non_local_path_before_network(self):
        root = ctk.CTk()
        root.withdraw()
        window = FriendsWindow(root)
        try:
            with patch.object(window.opener, "open") as opener:
                for path in ("http://example.invalid", "//example.invalid", "/health#fragment", "/health\n"):
                    with self.subTest(path=path), self.assertRaises(ValueError):
                        window.api(path)
                opener.assert_not_called()
        finally:
            window.destroy()
            self.close_root(root)

    def test_invalid_notification_payload_preserves_existing_cards(self):
        from sparkyfriends_ui import InvalidApiResponse
        root = ctk.CTk()
        root.withdraw()
        window = FriendsWindow(root)
        try:
            with patch.object(window, "api", return_value={"data": {"nick": "TestFox"}}):
                window.dashboard()
                self.drain(root, window)
            window.render_notifications([{"id": 1, "kind": "message", "seen": False}])
            before = list(window.cards.winfo_children())
            for rows in (None, {}, [{"id": 1, "kind": "message", "seen": "false"}], [{"id": True, "kind": "message", "seen": False}]):
                with self.subTest(rows=rows), self.assertRaises(InvalidApiResponse):
                    window.render_notifications(rows)
                self.assertEqual(window.cards.winfo_children(), before)
        finally:
            window.destroy()
            self.close_root(root)

    def test_invalid_friends_payload_preserves_existing_cards(self):
        from sparkyfriends_ui import InvalidApiResponse
        root = ctk.CTk()
        root.withdraw()
        window = FriendsWindow(root)
        try:
            with patch.object(window, "api", return_value={"data": {"nick": "TestFox"}}):
                window.dashboard()
                self.drain(root, window)
            window.render_friends([{"id": 2, "nick": "IceWolf"}])
            before = list(window.cards.winfo_children())
            for rows in (None, {}, [{"id": True, "nick": "IceWolf"}], [{"id": 2, "nick": ""}]):
                with self.subTest(rows=rows), self.assertRaises(InvalidApiResponse):
                    window.render_friends(rows)
                self.assertEqual(window.cards.winfo_children(), before)
        finally:
            window.destroy()
            self.close_root(root)

    def test_invalid_chat_history_preserves_current_view(self):
        from sparkyfriends_ui import InvalidApiResponse
        root = ctk.CTk()
        root.withdraw()
        window = FriendsWindow(root)
        try:
            with patch.object(window, "api", return_value={"data": {"nick": "TestFox"}}):
                window.dashboard()
                self.drain(root, window)
            window.render_chat(2, [{"sender": 2, "phrase": "hello"}])
            before = list(window.cards.winfo_children())
            for rows in (None, {}, [{"sender": True, "phrase": "hello"}], [{"sender": 2, "phrase": []}]):
                with self.subTest(rows=rows), self.assertRaises(InvalidApiResponse):
                    window.render_chat(2, rows)
                self.assertEqual(window.cards.winfo_children(), before)
        finally:
            window.destroy()
            self.close_root(root)

    def test_invalid_party_payload_preserves_current_view(self):
        from sparkyfriends_ui import InvalidApiResponse
        root = ctk.CTk()
        root.withdraw()
        window = FriendsWindow(root)
        try:
            with patch.object(window, "api", return_value={"data": {"nick": "TestFox"}}):
                window.dashboard()
                self.drain(root, window)
            window.render_parties([{"id": 2, "mode": "rpg"}], [])
            before = list(window.cards.winfo_children())
            for rows, friends in ((None, []), ([{"id": True, "mode": "rpg"}], []), ([], [{"id": 2, "nick": None}])):
                with self.subTest(rows=rows, friends=friends), self.assertRaises(InvalidApiResponse):
                    window.render_parties(rows, friends)
                self.assertEqual(window.cards.winfo_children(), before)
            with self.assertRaises(InvalidApiResponse):
                window.render_invitations([{"id": 2, "mode": []}])
            self.assertEqual(window.cards.winfo_children(), before)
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
