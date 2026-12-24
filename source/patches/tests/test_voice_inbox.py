from queue import Queue
from threading import Event, Lock
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from voice_inbox import read_inbox
from sparky_identity import SessionEnded


@pytest.mark.parametrize("reason", ["logout", "account", "client", "closing", "success", "expired", "retry"])
def test_account_bound_inbox(reason):
    results = Queue()
    app = SimpleNamespace(_closing=False, dispatch_ui=results.put)
    social = SimpleNamespace(client=object(), account=object(), cancel=Event(),
                             app=app, session_lock=Lock(), busy=False)
    deliver, retry, expired = Mock(), Mock(), Mock()

    def task(client):
        assert social.session_lock.locked() and client is social.client
        if reason == "expired":
            raise SessionEnded("expired")
        if reason == "retry":
            raise TimeoutError()
        return "incoming"

    read_inbox(social, task, deliver, retry, expired)
    callback = results.get(timeout=3)
    assert not social.busy
    if reason == "logout":
        social.cancel.set()
    if reason in ("account", "client"):
        setattr(social, reason, object())
    if reason == "closing":
        app._closing = True
    callback()
    assert deliver.call_count == int(reason == "success")
    assert retry.call_count == int(reason == "retry")
    assert expired.call_count == int(reason == "expired")


def test_retry_checks_service_and_does_not_repeat_decline(monkeypatch):
    from desktop_voice import VoicePanel, available

    chat = Mock()
    chat.social.busy = chat.app._closing = False
    read = Mock()
    monkeypatch.setattr("desktop_voice.read_inbox", read)
    panel = VoicePanel(chat)
    panel.activate("room")
    panel.invite = Mock()
    panel.draw = Mock()
    panel.decline()
    _, _, _, failed, _ = read.call_args.args
    failed()
    assert panel.invite is None and panel.call is None
    delay, resume = chat.app.after.call_args.args
    assert delay == 12000
    resume()
    assert read.call_args.args[1] is available
    panel.close()
    count = read.call_count
    resume()
    failed()
    assert read.call_count == count and panel.room is None
