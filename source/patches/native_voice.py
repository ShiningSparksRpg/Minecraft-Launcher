"""Stateful Sparky chat signalling. No microphone or networking on import."""
from dataclasses import dataclass
from uuid import uuid4

from native_chat import UUID, ID
from native_services import check

PATH = "/api/project/chats/voice"


@dataclass(frozen=True)
class Invitation:
    room: str
    call: str
    caller: str
    group: str = ""


def valid(value):
    return isinstance(value, str) and UUID.fullmatch(value)


class Voice:
    """One device tab. Serialize operations with the existing Sparky ID worker."""

    def __init__(self):
        self.tab = str(uuid4())
        self.room = self.call = self.actor = None

    def request(self, client, op, **fields):
        client._require_account()
        check(self.actor is None or self.actor == client.account.id)
        return client._request("POST", PATH, json=dict(op=op, tab=self.tab, **fields))

    def poll(self, client):
        result = self.request(client, "poll")
        if result.get("busy"):
            self.clear()
            return None
        if result.get("incoming") is True:
            self.clear()
            check(valid(result.get("room")) and valid(result.get("id")))
            name = result.get("caller")
            check(isinstance(name, str) and 0 < len(name) <= 80)
            return Invitation(result["room"], result["id"], name)
        if "id" not in result:
            self.clear()
            return None
        check(self.call and result["id"] == self.call and result.get("room") == self.room)
        return self.snapshot(client, result)

    def direct_invitation(self, client):
        invite = self.invitation(client)
        return invite if invite and not invite.group else None

    def invitation(self, client):
        """Check room permissions on receipt without joining or opening audio."""
        invite = self.poll(client)
        if not isinstance(invite, Invitation):
            return None
        listing = client._request("GET", "/api/project/chats")
        features, rooms = listing.get("features"), listing.get("rooms")
        if not isinstance(features, dict) or features.get("voice") is not True:
            return None
        if not isinstance(rooms, list):
            return None
        for room in rooms:
            if (isinstance(room, dict) and room.get("id") == invite.room
                    and room.get("kind") == "group" and room.get("state") == "active"
                    and room.get("muted") is False and isinstance(room.get("title"), str)
                    and 0 < len(room["title"].strip()) <= 80
                    and isinstance(room.get("participants"), list)
                    and invite.caller in room["participants"]):
                return Invitation(invite.room, invite.call, invite.caller, room["title"])
            if (isinstance(room, dict) and room.get("id") == invite.room
                    and room.get("kind") == "direct" and room.get("state") == "active"
                    and room.get("muted") is False and room.get("title") == invite.caller):
                return invite
        return None

    def accept_group(self, client, invite):
        check(isinstance(invite, Invitation) and invite.group and self.invitation(client) == invite)
        return self.join(client, invite)

    def accept_direct(self, client, invite):
        check(isinstance(invite, Invitation) and self.direct_invitation(client) == invite)
        return self.join(client, invite)

    def start(self, client, room):
        check(not self.call and valid(room))
        return self.enter(client, room, self.request(client, "start", room=room))

    def join(self, client, invite):
        check(not self.call and valid(invite.room) and valid(invite.call))
        result = self.request(client, "join", room=invite.room, id=invite.call)
        check(result.get("id") == invite.call)
        return self.enter(client, invite.room, result)

    def decline(self, client, invite):
        check(not self.call and valid(invite.room) and valid(invite.call))
        self.request(client, "decline", room=invite.room, id=invite.call)

    def enter(self, client, room, result):
        check(result.get("room") == room and valid(result.get("id")))
        check(isinstance(result.get("ice"), dict))
        snapshot = self.snapshot(client, result)
        self.room, self.call, self.actor = room, result["id"], client.account.id
        return snapshot

    def snapshot(self, client, result):
        peers = result.get("peers")
        check(isinstance(peers, list) and 1 <= len(peers) <= 6)
        check(all(isinstance(p, str) and ID.fullmatch(p) for p in peers))
        check(len(peers) == len(set(peers)) and result.get("self") == client.account.id in peers)
        signals = result.get("signals")
        check(isinstance(signals, dict))
        for peer, signal in signals.items():
            check(peer in peers and peer != client.account.id and isinstance(signal, dict))
            expected = "offer" if peers.index(peer) < peers.index(client.account.id) else "answer"
            check(signal.get("type") == expected and isinstance(signal.get("sdp"), str))
        return result

    def clear(self):
        self.room = self.call = self.actor = None

    def leave(self, client):
        if self.call:
            try:
                self.request(client, "leave", room=self.room, id=self.call)
            finally:
                self.clear()

    def signal(self, client, peer, description):
        check(self.call and isinstance(peer, str) and ID.fullmatch(peer) and peer != self.actor)
        check(description["type"] in ("offer", "answer"))
        self.request(client, "signal", room=self.room, id=self.call, to=peer,
                     type=description["type"], sdp=description["sdp"])
