"""Public chat rooms. The private invitation inbox remains separate."""
from group_call import GroupCall
from native_voice import Voice, valid
from native_chat import ID
from native_services import check


def directory(client, *, grouped=False):
    rows = Voice().request(client, "room-list", grouped=grouped).get("rooms")
    check(isinstance(rows, list) and 0 < len(rows) <= 40)
    result, genres = [], {}
    for row in rows:
        check(isinstance(row, dict) and valid(row.get("id")))
        title = row.get("title")
        check(isinstance(title, str) and 0 < len(title.strip()) <= 48)
        count, capacity = row.get("count"), row.get("capacity")
        check(type(count) is int and type(capacity) is int and 0 <= count <= capacity <= 6)
        check(isinstance(row.get("icon"), str))
        glyph = {"audio": "friends", "box": "cube", "pick": "library", "play": "play"}.get(row.get("icon"))
        check(glyph is not None)
        result.append((row["id"], title, count, capacity, glyph))
        if grouped:
            name = row.get("genre")
            check(isinstance(name, str) and 0 < len(name.strip()) <= 32)
            bucket = genres.setdefault(name, [])
            check(len(bucket) < 10 and (not bucket or bucket[0][-1] == glyph))
            bucket.append(result[-1])
    check(len({row[0] for row in result}) == len(result))
    if grouped:
        return {name: tuple(bucket) for name, bucket in genres.items()}
    return tuple(result)


def genre_directory(client):
    return directory(client, grouped=True)


class RoomVoice(Voice):
    def __init__(self, muted):
        super().__init__()
        self.muted = muted
        self.members = ()

    def request(self, client, op, **fields):
        if op == "poll":
            fields.update(id=self.call, room=self.room, muted=self.muted.is_set())
        elif op == "signal":
            fields["instance"] = dict((m[0], m[3]) for m in self.members)[fields["to"]]
        elif op == "start":
            op = "enter"
        return super().request(client, "room-" + op, **fields)

    def snapshot(self, client, result):
        super().snapshot(client, result)
        rows = result.get("members")
        check(isinstance(rows, list) and len(rows) == len(result["peers"]))
        members = []
        for uid, item in zip(result["peers"], rows):
            check(isinstance(item, dict) and item.get("id") == uid and ID.fullmatch(uid))
            name, instance = item.get("username"), item.get("instance")
            check(isinstance(name, str) and 0 < len(name) <= 80 and valid(instance))
            check(type(item.get("muted")) is bool)
            members.append((uid, name, item["muted"], instance))
        self.members = tuple(members)
        return result


class PublicRoom(GroupCall):
    public_room = True

    def __init__(self, *args):
        super().__init__(*args)
        self.muted.set()
        self.voice = RoomVoice(self.muted)

    def microphone(self, audio):
        try:
            audio.set_input(not self.muted.is_set())
        except Exception:
            self.mute(True)
            self.notify("no_mic")

    def mute(self, value):
        # Muting takes effect immediately, even while the worker is in an HTTP request.
        if value:
            super().mute(True)
        elif not self.cancelled():
            self.muted.clear()
