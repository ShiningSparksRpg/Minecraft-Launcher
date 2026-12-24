from unittest.mock import Mock

import pytest

import native_quests as api
from sparky_identity import ProjectError


@pytest.fixture
def client():
    client = Mock()
    client.account.id = "10"
    client._request.return_value = {"data": dict(
        period="daily", startDate="2026-12-24", canSwap=True, items=[
            dict(slot=i, taskNo=i + 3, title="Голосование", instruction="Проголосуй",
                 xp=100, current=int(i == 0), target=1, claimed=i == 2, difficulty="easy")
            for i in range(3)])}
    return client


@pytest.mark.parametrize("bad", [
    {"claimed": 1}, {"slot": False}, {"taskNo": 4}, {"taskNo": -1},
    {"xp": True}, {"target": 0}, {"current": 3}, {"difficulty": None}, {"instruction": ""}])
def test_bad_row(client, bad):
    client._request.return_value["data"]["items"][0].update(bad)
    with pytest.raises(ProjectError):
        api.load(client)


@pytest.mark.parametrize("bad", [
    {"period": "weekly"}, {"startDate": "2026-02-29"}, {"canSwap": 1}, {"items": []}])
def test_bad_plan(client, bad):
    client._request.return_value["data"].update(bad)
    with pytest.raises(ProjectError):
        api.load(client)


def test_wrong_owner_and_invalid_slot(client):
    plan = api.load(client)
    client._request.reset_mock()
    for i in (-1, False, 1, 2, 3):
        with pytest.raises(ProjectError):
            plan.claim(client, i)
    with pytest.raises(ProjectError):
        plan.swap(client, 2)
    client.account.id = "11"
    for action in (plan.claim, plan.swap):
        with pytest.raises(ProjectError):
            action(client, 0)
    client._request.assert_not_called()


@pytest.mark.parametrize("action", ["claim", "swap"])
def test_no_automatic_replay_after_disconnect(client, action):
    plan = api.load(client)
    client._request.reset_mock()
    client._request.side_effect = ProjectError("offline")
    with pytest.raises(ProjectError, match="offline"):
        getattr(plan, action)(client, 0)
    client._request.assert_called_once_with("PUT", api.PATH, json=dict(
        period="daily", startDate=plan.start, slot=0, taskNo=3, action=action))


def test_mismatched_response(client):
    plan = api.load(client)
    client._request.return_value["data"]["canSwap"] = False
    with pytest.raises(ProjectError):
        plan.swap(client, 0)
    client._request.return_value = {"data": {"xp": 101}}
    with pytest.raises(ProjectError):
        plan.claim(client, 0)
