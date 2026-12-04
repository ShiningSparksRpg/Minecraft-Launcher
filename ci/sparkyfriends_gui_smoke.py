"""Smoke test of the actual Tk window, with a controlled API response."""
import unittest
from unittest.mock import patch
import customtkinter as ctk
from sparkyfriends_ui import FriendsWindow

class FriendsGuiSmoke(unittest.TestCase):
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
                root.update()
                window.friends()
                root.update()
                self.assertGreater(len(window.cards.winfo_children()),0)
                window.chat(2)
                root.update()
                window.moderation()
                root.update()
                self.assertGreater(len(window.cards.winfo_children()),0)
        finally:
            if window is not None:
                window.destroy()
            root.destroy()

if __name__=="__main__":
    unittest.main()
