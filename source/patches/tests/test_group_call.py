from array import array
from unittest.mock import Mock
from uuid import uuid4

import pytest

from native_voice import Voice, Invitation
from sparky_identity import ProjectError


@pytest.mark.parametrize("change", [{"state": "pending"}, {"muted": True}, {"participants": ["Other"]},
                                    {"title": ""}, {"kind": "direct"}, {"id": str(uuid4())}, {}])
def test_invite_requires_current_group_and_caller(change):
    client = Mock()
    room, call = str(uuid4()), str(uuid4())
    item = dict(kind="group", title="Команда", participants=["Snow", "Jet"], id=room,
                state="active", muted=False)
    item.update(change)
    client._request.side_effect = [
        dict(room=room, id=call, incoming=True, caller="Snow"),
        dict(features=dict(voice=True), rooms=[item])]
    value = Voice().invitation(client)
    assert value == (None if change else Invitation(room, call, "Snow", "Команда"))


def test_cannot_join_changed_group():
    client = Mock()
    state = Voice()
    invite = Invitation(str(uuid4()), str(uuid4()), "Jet", "Команда")
    state.invitation = Mock(return_value=None)
    with pytest.raises(ProjectError):
        state.accept_group(client, invite)
    client._request.assert_not_called()


def test_audio_fanout_bounded_and_muted_for_late_joiners():
    pytest.importorskip("aiortc")
    from group_audio import Fanout, BLOCK, SILENCE, mix
    mic = Fanout()
    a, b = mic.add("a"), mic.add("b")
    block = array("h", [24000, -24000] * (BLOCK // 2)).tobytes()
    for _ in range(10):
        mic.capture(block)
    assert len(a.frames) == len(b.frames) == 4
    mic.mute(True)
    c = mic.add("c")
    mic.capture(block)
    assert not any(t.frames for t in (a, b, c))
    mic.remove("b")
    mic.mute(False)
    mic.capture(block)
    assert a.frames[0] == c.frames[0] == block and not b.frames
    for key in ("d", "e", "f"):
        mic.add(key)
    with pytest.raises(ValueError):
        mic.add("g")
    mic.stop()
    assert not mic.tracks and a.readyState == c.readyState == "ended"
    assert mix([]) == SILENCE
    assert mix([block]) == block
    assert array("h", mix([block, block])).tolist() == [32767, -32768] * (BLOCK // 2)
