from unittest.mock import Mock
from uuid import uuid4

import pytest

import native_groups as groups
from sparky_identity import Account, Person, ProjectError


@pytest.fixture
def client():
    api = Mock()
    api.account = Account("1", "Snow")
    api._request.return_value = {"rooms": [
        {"kind": "direct"},
        dict(kind="group", id=str(uuid4()), state="pending", title="Команда",
             participants=["Snow", "Pixel"], unread=2, muted=True)]}
    return api


def test_old_invite_cannot_leave_accepted_group(client):
    pending, = groups.groups(client)
    client._request.return_value["rooms"][1]["state"] = "active"
    with pytest.raises(ProjectError, match="Статус участия"):
        pending.leave(client)
    assert all(call.args[0] == "GET" for call in client._request.call_args_list)


@pytest.mark.parametrize("roster", [(), (("2", "Other"),), (("3", "Pixel"),)])
def test_stale_selection_never_invites_new_owner_of_username(client, roster):
    selected = Person(Account("2", "Pixel"), "accepted")
    client.people.return_value = [Person(Account(*item), "accepted") for item in roster]
    with pytest.raises(ProjectError, match="Список друзей"):
        groups.create(client, "Команда", [selected])
    client._request.assert_not_called()


def test_pending_consent_and_account_change(client):
    group, = groups.groups(client)
    assert group.muted and group.pending and group.unread == 0
    client._request.reset_mock()
    with pytest.raises(ProjectError):
        group.messages(client)
    with pytest.raises(ProjectError):
        group.send(client, groups.chat.draft("test"))
    with pytest.raises(ProjectError):
        group.read_through(client, "1")
    client.account = Account("2", "Pixel")
    with pytest.raises(ProjectError):
        group.accept(client)
    with pytest.raises(ProjectError):
        group.leave(client)
    client._request.assert_not_called()


@pytest.mark.parametrize("names", [[], ["Snow"], ["Fish", "fish"], ["friend"] * 20, ["x/y"]])
def test_bad_invite(client, names):
    people = [Person(Account(str(i + 2), name), "accepted") for i, name in enumerate(names)]
    if names == ["Snow"]:
        people = [Person(client.account, "accepted")]
    with pytest.raises(ProjectError):
        groups.create(client, "Команда", people)
    client._request.assert_not_called()


def test_only_confirmed_friends(client):
    friend = Person(Account("2", "Pixel"), "pending")
    with pytest.raises(ProjectError):
        groups.create(client, "Команда", [friend])
    client._request.assert_not_called()


def test_pending_guest_does_not_prevent_active_members_from_chatting(client):
    client._request.return_value["rooms"][1]["state"] = "active"
    group, = groups.groups(client)
    members = [{"state": state} for state in ("active", "active", "pending")]
    client._request.return_value = dict(room=dict(kind="group", members=members), messages=[])
    assert group.messages(client) == ([], None, True)
    with pytest.raises(ProjectError):
        groups.chat.messages(client, group.room)
    client._request.return_value["room"]["kind"] = "direct"
    with pytest.raises(ProjectError):
        group.messages(client)
