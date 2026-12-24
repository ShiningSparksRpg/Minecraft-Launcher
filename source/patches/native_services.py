"""Read the same Sparky ID data as the site without rendering any HTML."""
from datetime import date, datetime
import re

from sparky_identity import ProjectError, SessionEnded

NOTICES = "/api/project/notifications"
AWARDS = "/api/project/growth/v1/me/achievements"
NOTICE_ID = re.compile(r"(?:request|message|event|alert|incident|match):[1-9][0-9]{0,19}|group:[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")
CURSOR = re.compile(r"[A-Za-z0-9_-]{1,512}")


def check(valid):
    if not valid:
        raise ProjectError("Не удалось проверить данные Sparky ID. Обновите раздел.")


def number(n):
    return type(n) is int and 0 <= n < 10**12


def items(data):
    check(isinstance(data, dict))
    rows = data.get("items")
    check(isinstance(rows, list) and len(rows) <= 500)
    seen = set()
    for row in rows:
        check(isinstance(row, dict))
        key = row.get("id")
        check(isinstance(key, str) and 0 < len(key) <= 128 and key not in seen)
        seen.add(key)
    return rows


def achievements(client):
    client._require_account()
    rows = items(client._request("GET", AWARDS).get("data"))
    for entry in rows:
        for key in ("label", "description"):
            check(isinstance(entry.get(key), str) and 0 < len(entry[key]) <= 1024)
        for key in ("xp", "current", "target"):
            check(number(entry.get(key)))
        check(entry["target"] and entry["current"] <= entry["target"])
        check(type(entry.get("adjusted")) is bool and "earned" in entry)
        if entry["earned"] is not None:
            check(not entry["adjusted"] and isinstance(entry["earned"], str))
            try:
                date.fromisoformat(entry["earned"])
            except ValueError:
                check(False)
    return rows


def notices(client, *, before=None, mark=None):
    client._require_account()
    if mark is not None:
        check(before is None and isinstance(mark, str) and (mark == "all" or NOTICE_ID.fullmatch(mark)))
        path = "/read-all" if mark == "all" else "/" + mark + "/read"
        data = client._request("POST", NOTICES + path, json={})
    else:
        check(before is None or isinstance(before, str) and CURSOR.fullmatch(before))
        data = client._request("GET", NOTICES, params={"before": before} if before else {})
    rows = items(data)
    check(number(data.get("unread")))
    cursor = data.get("nextCursor")
    check(cursor is None or isinstance(cursor, str) and CURSOR.fullmatch(cursor) and cursor != before)
    result = []
    for row in rows:
        check(NOTICE_ID.fullmatch(row["id"]) and type(row.get("read")) is bool)
        check(isinstance(row.get("kind"), str))
        name = row.get("actorName") or ""
        check(isinstance(name, str) and len(name) <= 128)
        stamp = row.get("createdAt")
        try:
            when = datetime.fromisoformat(stamp).astimezone().strftime("%d.%m.%Y в %H:%M") if stamp else ""
        except (ValueError, TypeError, OverflowError, OSError):
            check(False)
        result.append((row["id"], row["kind"], " · ".join(filter(None, (name, when))), row["read"]))
    return data["unread"], result, cursor


def profile(client):
    client._require_account()

    def optional(fetch):
        try:
            return fetch()
        except SessionEnded:
            raise
        except ProjectError:
            return None

    return (optional(client.people), optional(lambda: achievements(client)),
            client.unread(), client.wallet())
