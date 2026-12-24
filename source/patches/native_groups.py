"""Group conversations use the existing Sparky Friends identity and membership."""
from dataclasses import dataclass
import re

import native_chat as chat
from native_services import check
from sparky_identity import ProjectError

PATH = "/api/project/chats"


@dataclass(frozen=True)
class Group:
    actor: str
    room: str
    title: str
    pending: bool
    unread: int
    muted: bool
    participants: tuple[str, ...]
    inviter: str = ""

    def validate(self, client, pending=False):
        client._require_account()
        check(self.actor == client.account.id and self.pending is pending)

    def accept(self, client):
        self.validate(client, pending=True)
        chat.accept(client, self.room)

    def leave(self, client):
        self.validate(client, self.pending)
        # The API uses "leave" both for declining and leaving an active group.
        current = next((g for g in groups(client) if g.room == self.room), None)
        if current is None or current.pending != self.pending:
            raise ProjectError("Статус участия изменился. Обновите список групп.")
        client._request("POST", chat.endpoint(client, self.room) + "/membership",
                        json={"action": "leave", "expectedState": "pending" if self.pending else "active"})

    def messages(self, client, before=None):
        self.validate(client)
        return chat.messages(client, self.room, before, kind="group")

    def send(self, client, pending):
        self.validate(client)
        return chat.send(client, self.room, pending)

    def read_through(self, client, last):
        self.validate(client)
        chat.read_through(client, self.room, last)


def groups(client):
    client._require_account()
    rows = client._request("GET", PATH).get("rooms")
    check(isinstance(rows, list) and len(rows) <= 100)
    result = {}
    for row in rows:
        check(isinstance(row, dict))
        if row.get("kind") != "group":
            continue
        room, state = row.get("id"), row.get("state")
        chat.endpoint(client, room)
        check(room not in result and state in ("active", "pending"))
        title, names = row.get("title"), row.get("participants")
        check(isinstance(title, str) and title.strip() and len(title) <= 80)
        check(isinstance(names, list) and 1 <= len(names) <= 20
              and all(isinstance(n, str) and 0 < len(n) <= 50 for n in names))
        unread, muted = row.get("unread"), row.get("muted", False)
        check(type(unread) is int and unread >= 0 and type(muted) is bool)
        pending = state == "pending"
        inviter = row.get("inviter", "")
        check(isinstance(inviter, str) and len(inviter) <= 50)
        result[room] = Group(client.account.id, room, title, pending,
                             0 if pending else unread, muted, tuple(names), inviter)
    return tuple(result.values())


def create(client, title, friends):
    client._require_account()
    if not isinstance(title, str) or not title.strip() or len(title.strip().encode("utf-16-le")) > 160:
        raise ProjectError("Введите название группы от 1 до 80 символов.")
    if not 1 <= len(friends) <= 19:
        raise ProjectError("Выберите от 1 до 19 друзей.")
    names = []
    ids = {client.account.id}
    for person in friends:
        user = person.account
        if (person.relationship != "accepted" or user.id in ids
                or not re.fullmatch(r"[a-zA-Z0-9_]{3,50}", user.username)):
            raise ProjectError("Проверьте список приглашённых друзей.")
        ids.add(user.id)
        names.append(user.username)
    check(len(set(n.lower() for n in names)) == len(names))
    # Invitations are sent by username. Check the selected IDs against a fresh roster.
    roster = {p.account.id: p.account.username for p in client.people()
              if p.relationship == "accepted"}
    if any(roster.get(p.account.id) != p.account.username for p in friends):
        raise ProjectError("Список друзей изменился. Выберите участников заново.")
    room = client._request("POST", PATH, json={
        "kind": "group", "title": title.strip(), "usernames": names,
        "expectedUserIds": [p.account.id for p in friends]}).get("id")
    chat.endpoint(client, room)
    return room
