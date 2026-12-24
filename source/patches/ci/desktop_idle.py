"""Exercise background refreshes in real Tk widgets with isolated, local data.

Run from the launcher source directory, with a graphical display.
Pass --measure to record the old version without applying regression assertions.
"""
import json
import os
from pathlib import Path
import sys
import tempfile
from threading import Event
from time import monotonic, sleep
from types import SimpleNamespace
from unittest.mock import Mock, patch


def check():
    import customtkinter as ctk
    from main import SparkyLauncher, MainAndAddonsTabs
    from native_groups import Group
    from sparky_identity import Account, Person
    import traceback

    scores = {}
    errors = []
    servers = [dict(id=i, name=f"Test {i}", address=f"s{i}.example.org", rank=i, online=True,
                    players_online=i, players_max=24, rating_points=12, version="1.21.1")
               for i in range(1, 11)]
    with (patch("tab_main.load_ranking", side_effect=lambda: ([dict(row) for row in servers], "OK")),
          patch("tab_main.load_ranking_images", return_value={}),
          patch.object(SparkyLauncher, "_check_launcher_updates"),
          patch.object(SparkyLauncher, "_check_scheduled_backups"),
          patch.object(MainAndAddonsTabs, "refresh_shaders"),
          patch("tab_profile_settings.list_microsoft_accounts", return_value=[]),
          patch("socket.socket.connect", side_effect=AssertionError("network disabled")),
          patch("webbrowser.open", return_value=False)):
        app = SparkyLauncher()
        app.geometry("1000x680+10+10")
        app.report_callback_exception = lambda *exc: errors.append("".join(traceback.format_exception(*exc)))
        shell, tabs = app.desktop, app.main_tabs
        social = shell.social

        def settle():
            until = monotonic() + 6
            while True:
                app.update()
                assert not errors, errors
                if not social.busy and not tabs._ranking_loading:
                    app.update_idletasks()
                    break
                assert monotonic() < until, "timeout"
                sleep(.01)

        def watch(key, container, action):
            settle()
            before = list(container.winfo_children())
            assert before and container.winfo_viewable(), key
            action()
            settle()
            scores[key] = sum(not w.winfo_exists() for w in before)
            assert container.winfo_viewable(), key

        def texts(parent):
            for w in parent.winfo_children():
                if isinstance(w, (ctk.CTkLabel, ctk.CTkButton)):
                    yield w.cget("text")
                yield from texts(w)

        try:
            settle()
            for theme in ("Light", "Dark"):
                ctk.set_appearance_mode(theme)
                case = theme + "/"
                client = Mock()
                client.people.return_value = (Person(Account("2", "Alice"), "accepted", "online"),)
                client.incoming.return_value = ()
                client.unread.return_value = 0
                social.client, social.account = client, Account("1", "QA")
                app.show_tab("home")
                social.refresh()
                watch(case+"home", shell.people, social.refresh)
                client.unread.return_value = 2
                watch(case+"home-unread", shell.people, social.refresh)
                assert shell.bell.cget("text") == "2"
                app.show_tab("servers")
                watch(case+"servers", tabs.servers_list, tabs.refresh_ranking)
                servers[0]["players_online"] = 17
                watch(case+"servers-online", tabs.servers_list, tabs.refresh_ranking)
                assert any("17/24" in text for text in texts(tabs.servers_list))
                app.show_tab("play")
                for _ in range(6):
                    settle()
                    sleep(.05)
                watch(case+"ranking", tabs.ranking_box, tabs.refresh_ranking)
                servers[0]["players_online"] = 1
                watch(case+"ranking-online", tabs.ranking_box, tabs.refresh_ranking)
                assert any("1/24 онлайн" in text for text in texts(tabs.ranking_box))
                app.show_tab("friends")
                settle()
                client.unread.return_value = 0
                watch(case+"friends-unread", social.list, social.refresh)
                client.people.return_value = (Person(Account("2", "Alice"), "accepted", "away"),)
                watch(case+"friends-presence", social.list, social.refresh)
                assert any("Отошёл" in text for text in texts(social.list))
                social.find("Alice")
                watch(case+"search", social.list, social.refresh)
                group = Group("1", "group", "Team", False, 0, False, ("1", "2"))
                with patch("native_groups.groups", return_value=(group,)):
                    social.select("groups")
                    watch(case+"groups", social.list, social.refresh)
                rooms = social.rooms
                rooms.enabled(True)
                folder = {"Test": (("id", "Test №1", 1, 6, "cube"),)}
                with patch("desktop_rooms.genre_directory", side_effect=lambda _: dict(folder)):
                    social.select("rooms")
                    settle()
                    rooms.choose("Test")
                    folder["Test"] = (("id", "Test №1", 2, 6, "cube"),)
                    watch(case+"rooms-occupancy", social.list, rooms.refresh)
                    assert "2 из 6" in list(texts(social.list))
                    for count in (6, 3):
                        folder["Test"] = (("id", "Test №1", count, 6, "cube"),)
                        watch(case+f"rooms-capacity-{count}", social.list, rooms.refresh)
                        assert ("Занято" if count == 6 else "Войти") in list(texts(social.list))
                    voice = SimpleNamespace(members=(("1", "QA", True, "a"), ("2", "Alice", False, "b")))
                    audio = SimpleNamespace(speaking=frozenset())
                    rooms.call = SimpleNamespace(voice=voice, audio=audio, muted=Event(), hang_up=Mock())
                    rooms.name = "Test №1"
                    rooms.call.muted.set()
                    rooms.active()
                    audio.speaking = frozenset({"2"})
                    watch(case+"room-speaking", social.list, rooms.active)
                    assert "Говорит" in list(texts(social.list))
                    rooms.call.muted.clear()
                    watch(case+"room-mic", social.list, rooms.active)
                    assert "Выключить микрофон" in list(texts(social.list))
                    rooms.leave()
                    settle()
                    social.select("friends")
                chat = shell.chat
                client.conversation.return_value = ("room", "active")
                messages = [("1", False, "Alice", "Hello")]
                with (patch("native_chat.messages", side_effect=lambda *a: (list(messages), None, True)),
                      patch.object(chat.voice, "listen")):
                    chat.open(client.people.return_value[0])
                    watch(case+"chat", chat.body, chat.poll)
                    messages.append(("2", True, "QA", "Hi"))
                    watch(case+"chat-new", chat.body, chat.poll)
                    assert "Hi" in list(texts(chat.body))
                    messages[0] = ("1", False, "Alice", "Edited")
                    chat.poll()
                    settle()
                    assert "Edited" in list(texts(chat.body)) and "Hello" not in list(texts(chat.body))
                    chat.render(messages, "1")
                    chat.rows = (list(messages), "1", True)
                    chat.render([messages[1], ("3", False, "Alice", "New")], "2")
                    settle()
                    assert "Edited" not in list(texts(chat.body))
                    assert "New" in list(texts(chat.body))
                    assert "Hi" in list(texts(chat.body))
                    app.show_tab("home")
                    assert not chat.body.winfo_children()
                social._guest()
                settle()
                assert not social.list.winfo_children()
                assert "Alice" not in list(texts(shell.people))
            print(json.dumps(scores, indent=2))
            if "--measure" not in sys.argv:
                assert not any(scores.values()), scores
        finally:
            app.destroy()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="sparky-idle-") as data:
        os.environ["APPDATA"] = data
        sys.path.insert(0, str(Path.cwd()))
        check()
