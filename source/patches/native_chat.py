"""Sparky ID direct conversations. Only validated room IDs reach the API."""
import re
from uuid import uuid4

from native_services import check
from sparky_identity import ProjectError

UUID = re.compile(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")
ID = re.compile(r"[1-9][0-9]{0,19}")


def endpoint(client, room):
    client._require_account()
    check(isinstance(room, str) and UUID.fullmatch(room))
    return "/api/project/chats/" + room


def accept(client, room):
    path = endpoint(client, room)
    client._request("POST", path + "/membership", json={"action": "accept"})


def messages(client, room, before=None, *, kind="direct"):
    check(kind in ("direct", "group"))
    path = endpoint(client, room)
    check(before is None or isinstance(before, str) and ID.fullmatch(before))
    data = client._request("GET", path + "/messages", params={"before": before} if before else {})
    rows = data.get("messages")
    check(isinstance(rows, list) and len(rows) <= 50)
    cursor = data.get("before")
    check(cursor is None or isinstance(cursor, str) and ID.fullmatch(cursor) and cursor != before)
    result = []
    for row in rows:
        check(isinstance(row, dict) and isinstance(row.get("id"), str) and ID.fullmatch(row["id"]))
        check(type(row.get("mine")) is bool and isinstance(row.get("username"), str))
        if row.get("status") == "deleted":
            text = "Сообщение удалено"
        elif (row.get("status") == "review" and row["mine"]) or row.get("status") == "published":
            if row.get("kind") == "text":
                text = row.get("body")
                check(isinstance(text, str) and len(text) <= 4000)
            else:
                text = "Стикер" if row.get("kind") == "sticker" else "Изображение"
            if row["status"] == "review":
                text += " · На проверке"
        else:
            continue
        result.append((row["id"], row["mine"], row["username"], text))
    info = data.get("room")
    check(isinstance(info, dict) and info.get("kind") == kind)
    members = info.get("members")
    check(isinstance(members, list) and (len(members) == 2 if kind == "direct" else 1 <= len(members) <= 20) and
          all(isinstance(m, dict) and m.get("state") in ("active", "pending") for m in members))
    if kind == "group":
        return result, cursor, sum(m["state"] == "active" for m in members) >= 2
    return result, cursor, all(m["state"] == "active" for m in members)


def read_through(client, room, last):
    path = endpoint(client, room)
    check(isinstance(last, str) and ID.fullmatch(last))
    client._request("POST", path + "/read", json={"id": last})


def draft(text):
    if not isinstance(text, str) or not text.strip() or len(text.encode("utf-16-le")) > 8000:
        raise ProjectError("Введите от 1 до 4000 символов.")
    return str(uuid4()), text.strip()


def send(client, room, pending):
    path = endpoint(client, room)
    key, text = pending
    check(UUID.fullmatch(key))
    data = client._request("POST", path + "/messages",
                           json={"kind": "text", "body": text, "clientKey": key})
    check(isinstance(data.get("id"), str) and ID.fullmatch(data["id"]))
    return data["id"]
