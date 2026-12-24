from unittest.mock import Mock

import pytest

import native_services as api
from sparky_identity import ProjectError, SessionEnded


def award(**overrides):
    return dict(dict(id="first.friend", label="Друг", description="Добавь друга",
                     adjusted=False, earned=None, target=1, current=1, xp=20), **overrides)


def test_progress_is_not_an_award():
    client = Mock()
    rows = [award(), award(id="second", adjusted=True), award(id="third", earned="2026-12-01")]
    client._request.return_value = {"data": {"items": rows}}
    assert api.achievements(client) == rows
    client._request.assert_called_once_with("GET", "/api/project/growth/v1/me/achievements")


@pytest.mark.parametrize("changes", [dict(target=0), dict(current=True), dict(current=2),
                                    dict(earned="yesterday"), dict(xp=-1),
                                    dict(earned="2026-12-01", adjusted=True)])
def test_bad_progress(changes):
    client = Mock()
    client._request.return_value = {"data": {"items": [award(**changes)]}}
    with pytest.raises(ProjectError):
        api.achievements(client)


def test_partial_profile_and_expired_session():
    client = Mock()
    client.people.side_effect = ProjectError()
    client._request.side_effect = ProjectError()
    client.unread.return_value = 0
    client.wallet.return_value = "Ваш баланс · 7"
    assert api.profile(client) == (None, None, 0, "Ваш баланс · 7")
    client._request.side_effect = SessionEnded()
    with pytest.raises(SessionEnded):
        api.profile(client)


def test_notifications_no_web_destinations():
    client = Mock()
    client._request.return_value = dict(unread=1, items=[dict(id="message:1", kind="message",
        actorName="Fox", read=False, href="https://example.invalid")], nextCursor="next")
    assert api.notices(client, before="last") == (1, [("message:1", "message", "Fox", False)], "next")
    client._request.assert_called_once_with("GET", api.NOTICES, params={"before": "last"})
    api.notices(client, mark="message:1")
    client._request.assert_called_with("POST", api.NOTICES + "/message:1/read", json={})
    api.notices(client, mark="all")
    client._request.assert_called_with("POST", api.NOTICES + "/read-all", json={})


@pytest.mark.parametrize("params", [dict(mark="../all"), dict(mark="request:0"),
    dict(mark="message:2/read"), dict(before="x", mark="all"), dict(before="/?"), dict(mark="")])
def test_bad_notification_action(params):
    client = Mock()
    with pytest.raises(ProjectError):
        api.notices(client, **params)
    client._request.assert_not_called()


def test_no_session_no_network():
    client = Mock()
    client._require_account.side_effect = SessionEnded()
    for fetch in (api.profile, api.notices, api.achievements):
        with pytest.raises(SessionEnded):
            fetch(client)
    client._request.assert_not_called()
