"""Sparky ID and friends. A launcher session never becomes a Minecraft credential."""
from dataclasses import dataclass
import re
from time import monotonic

import requests

from config import APP_VERSION
from project_services import ORIGIN

LOGIN = "/api/project/identity/browser-login"
WEB_LOGIN = "/api/project/identity/v2/launcher"
PAIR_URL = re.compile(r"https://sparky-project\.online/project-telegram-login\.html#launcher=[A-Za-z0-9_-]{43}")
FRIENDS = "/api/project/friends"
TELEGRAM = re.compile(r"https://t\.me/SparkyProject_bot/sparkyid\?startapp=spid_[A-Za-z0-9_-]{32}")


class ProjectError(Exception):
    """Only these local, non-sensitive messages may be shown by the launcher."""


class SessionEnded(ProjectError):
    pass


def identifier(value):
    if not re.fullmatch(r"[1-9][0-9]{0,19}", str(value)):
        raise ProjectError("Некорректный идентификатор Sparky ID.")
    return str(value)


@dataclass(frozen=True)
class Account:
    id: str
    username: str

    @classmethod
    def parse(cls, row):
        if not isinstance(row, dict) or not isinstance(row.get("username"), str) or not row["username"].strip():
            raise ProjectError("Не удалось проверить профиль Sparky ID.")
        return cls(identifier(row.get("id")), row["username"][:50])


@dataclass(frozen=True)
class Person:
    account: Account
    relationship: str
    presence: str = "offline"
    request_id: str | None = None
    retry: bool = False


class SparkyID:
    """Only a confirmed session may be persisted. Requests are serialized by the UI worker."""

    def __init__(self, *, persistent=False):
        self.persistent = persistent
        self.saved = False
        self.http = requests.Session()
        self.http.trust_env = False
        self.http.headers.update({"Origin": ORIGIN, "Accept": "application/json",
                                  "User-Agent": f"SparkyLauncher/{APP_VERSION} (Windows)"})
        self.account = None

    def forget(self):
        if self.persistent:
            import sparky_session
            sparky_session.forget()
            self.saved = False

    def restore(self):
        if not self.persistent or self.account:
            return None
        import sparky_session
        owner = sparky_session.restore_cookie(self.http)
        if not owner:
            return None
        self.saved = True
        try:
            account = Account.parse(self._request("GET", "/api/me").get("user"))
            if account.id != owner or not sparky_session.current(self.http):
                self.forget()
                return None
            self.account = account
            return account
        finally:
            if self.account is None:
                self.close()

    def _request(self, method, path, *, timeout=(4, 10), response_decoder=None, **kwargs):
        response = None
        try:
            response = self.http.request(method, ORIGIN + path, allow_redirects=False,
                                         timeout=timeout, **kwargs)
            if response.status_code == 401:
                if self.saved:
                    try:
                        self.forget()
                    except Exception:
                        pass
                self.close()
                raise SessionEnded("Сеанс завершён. Войдите в Sparky ID ещё раз.")
            if response.status_code == 404 and path.startswith("/api/project/chats/"):
                error = ProjectError("Чат недоступен. Обновите список переписок.")
                error.status = response.status_code
                raise error
            if response.status_code in (403, 409):
                error = ProjectError("Действие недоступно. Проверьте права или обновите список.")
                error.status = response.status_code
                raise error
            if response.status_code == 429:
                error = ProjectError("Слишком много запросов. Повторите позже.")
                error.status = 429
                raise error
            if not 200 <= response.status_code < 300:
                error = ProjectError("Сервис временно недоступен. Повторите позже.")
                error.status = response.status_code
                raise error
            data = response_decoder(response) if response_decoder else response.json()
        except (requests.RequestException, ValueError) as exc:
            error = ProjectError("Не удалось связаться со Sparky Project.")
            # Give opt-in callers a classification only, never raw request details.
            error.interrupted = (isinstance(exc, (requests.Timeout, requests.ConnectionError,
                                                   requests.exceptions.ChunkedEncodingError))
                                 and not isinstance(exc, requests.exceptions.SSLError))
            raise error from None
        finally:
            if kwargs.get("stream") and response is not None:
                response.close()
        if not isinstance(data, dict) or data.get("success") is not True:
            raise ProjectError("Не удалось подтвердить ответ Sparky Project.")
        return data

    def login(self, open_telegram, cancel):
        return self._login(LOGIN, open_telegram, cancel)

    def login_with_browser(self, open_browser, cancel):
        """Display the PIN locally. Never include it in the URL or persist it."""
        return self._login(WEB_LOGIN, open_browser, cancel)

    def login_available(self, show_pairing, open_telegram, cancel):
        """Old sites keep their Mini App until the shared flow is enabled."""
        try:
            options = self._request("GET", "/api/auth/options")
        except ProjectError:
            self.close()
            raise
        if options.get("providerAuth") is True:
            return self.login_with_browser(show_pairing, cancel)
        return self.login(open_telegram, cancel)

    def _login(self, endpoint, opener, cancel):
        if self.account:
            raise ProjectError("Сначала выйдите из Sparky ID.")
        try:
            challenge = self._request("POST", endpoint, json={})
            url, ttl = challenge.get("url"), challenge.get("expiresIn")
            web = endpoint == WEB_LOGIN
            pattern = PAIR_URL if web else TELEGRAM
            if not isinstance(url, str) or not pattern.fullmatch(url) or type(ttl) is not int or not 1 <= ttl <= 300:
                raise ProjectError("Не удалось проверить ссылку Sparky ID.")
            pin = challenge.get("pin")
            if web and (not isinstance(pin, str) or not re.fullmatch(r"[0-9]{8}", pin)):
                raise ProjectError("Не удалось проверить код Лаунчера.")
            until = monotonic() + ttl
            if cancel.is_set():
                return None
            if not (opener(url, pin) if web else opener(url)):
                raise ProjectError("Не удалось открыть вход. Проверьте браузер по умолчанию.")
            while not cancel.wait(2):
                if monotonic() >= until:
                    raise ProjectError("Время подтверждения истекло. Начните вход заново.")
                state = self._request("GET", endpoint).get("status")
                if state == "pending":
                    continue
                if state != "approved":
                    raise ProjectError("Вход не подтверждён.")
                if cancel.is_set():
                    return None
                self._request("POST", endpoint + "/complete", json={})
                self.account = Account.parse(self._request("GET", "/api/me").get("user"))
                if cancel.is_set():
                    self.logout()
                    return None
                if self.persistent:
                    import sparky_session
                    try:
                        self.saved = sparky_session.remember(self.http, self.account)
                    except Exception:
                        self.saved = False
                return self.account
            return None
        finally:
            if self.account is None:
                self.close()

    def _require_account(self):
        if not self.account:
            raise SessionEnded("Войдите в Sparky ID.")

    def profile_skin(self):
        import base64
        self._require_account()
        owner = self.account.id
        data = self._request("GET", "/api/project/profile/skin")
        if data.get("account") != owner or not self.account or self.account.id != owner:
            raise ProjectError("Профиль изменился. Повторите загрузку.")
        skin = data.get("skin")
        if skin is None:
            raise ProjectError("Сначала выберите PNG в профиле Sparky ID.")
        rgba = skin.get("rgba") if isinstance(skin, dict) else None
        if isinstance(rgba, str) and len(rgba) <= 87384:
            try:
                pixels = base64.b64decode(rgba, validate=True)
            except ValueError:
                pixels = b""
            if len(pixels) in (8192, 16384, 32768, 65536):
                return pixels
        raise ProjectError("Неверный формат скина.")

    def installer_get(self, url, *, headers, allow_redirects, timeout, stream):
        """Only send desktop credentials to the official immutable Windows installer."""
        self._require_account()
        pattern = re.escape(ORIGIN) + r"/launcher/releases/([0-9]+\.[0-9]+\.[0-9]+)/SparkyLauncher-Setup-\1\.exe"
        if (not re.fullmatch(pattern, url) or allow_redirects is not False or stream is not True
                or set(headers) - {"User-Agent", "Accept-Encoding", "Range"}):
            raise ProjectError("Адрес установщика не прошёл проверку.")
        response = self.http.get(url, headers=headers, allow_redirects=False, timeout=timeout, stream=True)
        if response.status_code == 401:
            response.close()
            self.close()
            raise SessionEnded("Сеанс истёк. Войдите в Sparky ID для скачивания обновления.")
        return response

    def _pages(self, path, params):
        before = None
        for _ in range(250):
            data = self._request("GET", path, params=dict(params, **({"before": before} if before else {})))
            items = data.get("items")
            if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
                raise ProjectError("Не удалось получить список друзей.")
            yield from items
            if data.get("nextCursor") is None:
                return
            cursor = identifier(data["nextCursor"])
            if before and int(cursor) >= int(before):
                break
            before = cursor
        raise ProjectError("Не удалось загрузить весь список. Обновите его ещё раз.")

    def people(self, query=""):
        self._require_account()
        query = query.strip()
        if len(query) > 50 or (query and len(query) < 2 and not query.isdecimal()):
            raise ProjectError("Введите Sparky ID или от 2 до 50 символов никнейма.")
        params = {"mode": "auto", "q": query} if query else {"mode": "friends"}
        people = {}
        for row in self._pages(FRIENDS + "/v4/people", params):
            person = Account.parse(row)
            relation = row.get("relationship")
            if person.id == self.account.id:
                continue
            if not query and (row.get("friend") is not True or relation != "accepted"):
                continue
            req = identifier(row["requestId"]) if row.get("requestId") else None
            presence = row.get("presence")
            people[person.id] = Person(person, relation, presence if isinstance(presence, str) else "offline", req,
                                       relation == "declined" and row.get("requestOutgoing") is True)
        return tuple(sorted(people.values(), key=lambda p: p.account.username.casefold()))

    def incoming(self):
        self._require_account()
        requests_by_id = {}
        for row in self._pages(FRIENDS, {"view": "incoming"}):
            if row.get("status") != "pending" or row.get("outgoing") not in (0, False):
                continue
            person = Account.parse({"id": row.get("user_id"), "username": row.get("username")})
            if person.id != self.account.id:
                key = identifier(row.get("id"))
                requests_by_id[key] = Person(person, "incoming", request_id=key)
        return tuple(requests_by_id.values())

    def change(self, action, person):
        self._require_account()
        target = identifier(person.account.id)
        if target != self.account.id:
            if action == "request" and (person.relationship == "none" or person.retry):
                body = {"userId": target}
                if person.retry:
                    body["retryRequestId"] = identifier(person.request_id)
                return self._request("POST", FRIENDS + "/request", json=body)
            if action in ("accepted", "declined") and person.relationship == "incoming":
                key = identifier(person.request_id)
                return self._request("POST", f"{FRIENDS}/{key}/respond", json={"status": action})
            if action == "remove" and person.relationship == "accepted":
                return self._request("DELETE", FRIENDS + "/v4/relationships/" + target)
        raise ProjectError("Обновите список перед изменением дружбы.")

    def unread(self):
        self._require_account()
        try:
            total = self._request("GET", "/api/project/notifications").get("unread")
        except SessionEnded:
            raise
        except ProjectError:
            return None
        return total if type(total) is int and total >= 0 else None

    def heartbeat(self):
        self._require_account()
        try:
            self._request("POST", FRIENDS + "/v4/heartbeat", json={})
        except SessionEnded:
            raise
        except ProjectError:
            return False
        return True

    def conversation(self, person):
        self._require_account()
        if person.relationship != "accepted" or person.account.id == self.account.id:
            raise ProjectError("Для переписки нужна подтверждённая дружба.")
        data = self._request("POST", "/api/project/chats",
                             json={"kind": "direct", "usernames": [person.account.username],
                                   "expectedUserIds": [person.account.id]})
        room = data.get("id")
        if not isinstance(room, str) or not re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", room):
            raise ProjectError("Не удалось открыть разговор.")
        state = data.get("state", "active")
        if state not in ("active", "pending"):
            raise ProjectError("Чат недоступен.")
        return room, state

    def wallet(self):
        self._require_account()
        try:
            wallet = self._request("GET", "/api/project/sparks").get("data")
        except SessionEnded:
            raise
        except ProjectError:
            return "Баланс сейчас недоступен."
        if not isinstance(wallet, dict) or not re.fullmatch(r"[0-9]{1,24}", str(wallet.get("balance"))):
            return "Баланс сейчас недоступен."
        return f"Ваш баланс · {wallet['balance']}"

    def logout(self):
        try:
            if self.account:
                self._request("POST", "/api/logout", json={})
        finally:
            self.close()

    def close(self):
        self.account = None
        self.http.cookies.clear()
        self.http.close()
