"""Microsoft/Xbox/Minecraft Java Edition OAuth flow (public desktop client).

Requires a Microsoft Entra application configured as a public/native client and
an allowed loopback redirect. Passwords are never requested by this launcher.
"""
from __future__ import annotations
import base64, hashlib, json, os, secrets, socket, threading, time, urllib.parse, webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import requests
from config import GAME_DIR
from secure_store import store_secret, load_secret, delete_secret, store_credentials

AUTHORITY = "https://login.microsoftonline.com/consumers/oauth2/v2.0"
SCOPES = "XboxLive.signin offline_access"
TIMEOUT = 25


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _post_json(url: str, payload: dict, headers: dict | None = None) -> dict:
    response = requests.post(url, json=payload, headers=headers or {}, timeout=TIMEOUT)
    if not response.ok:
        try: detail = response.json()
        except Exception: detail = response.text[:500]
        raise RuntimeError(f"Запрос к службе авторизации завершился ошибкой HTTP {response.status_code}: {detail}")
    data = response.json()
    if not isinstance(data, dict):
        raise RuntimeError("Служба авторизации вернула неожиданный ответ.")
    return data


def _exchange_code(client_id: str, code: str, redirect_uri: str, verifier: str) -> dict:
    response = requests.post(AUTHORITY + "/token", data={
        "client_id": client_id, "grant_type": "authorization_code", "code": code,
        "redirect_uri": redirect_uri, "code_verifier": verifier, "scope": SCOPES,
    }, timeout=TIMEOUT)
    if not response.ok:
        raise RuntimeError(f"Microsoft не приняла OAuth-код (HTTP {response.status_code}). Проверьте Client ID и тип приложения.")
    return response.json()


def _minecraft_exchange(ms_access_token: str) -> tuple[str, str, str, str]:
    xbox = _post_json("https://user.auth.xboxlive.com/user/authenticate", {
        "Properties": {"AuthMethod": "RPS", "SiteName": "user.auth.xboxlive.com", "RpsTicket": "d=" + ms_access_token},
        "RelyingParty": "http://auth.xboxlive.com", "TokenType": "JWT"
    })
    xbl_token = xbox.get("Token")
    uhs = next((x.get("uhs") for x in xbox.get("DisplayClaims", {}).get("xui", []) if x.get("uhs")), None)
    if not xbl_token or not uhs:
        raise RuntimeError("Xbox Live не вернула необходимые данные профиля.")
    xsts = _post_json("https://xsts.auth.xboxlive.com/xsts/authorize", {
        "Properties": {"SandboxId": "RETAIL", "UserTokens": [xbl_token]},
        "RelyingParty": "rp://api.minecraftservices.com/", "TokenType": "JWT"
    })
    xsts_token = xsts.get("Token")
    xsts_uhs = next((x.get("uhs") for x in xsts.get("DisplayClaims", {}).get("xui", []) if x.get("uhs")), None)
    if not xsts_token or not xsts_uhs:
        raise RuntimeError("Xbox XSTS не выдала игровой токен. Возможно, аккаунт ограничен или регион не поддерживается.")
    mc = _post_json("https://api.minecraftservices.com/authentication/login_with_xbox", {
        "identityToken": f"XBL3.0 x={xsts_uhs};{xsts_token}"
    })
    mc_token = mc.get("access_token")
    if not mc_token:
        raise RuntimeError("Minecraft Services не выдала игровой токен.")
    ent = requests.get("https://api.minecraftservices.com/entitlements/mcstore", headers={"Authorization": "Bearer " + mc_token}, timeout=TIMEOUT)
    if ent.status_code == 404:
        raise RuntimeError("Для этого Microsoft-аккаунта не обнаружена лицензия Minecraft Java Edition.")
    if not ent.ok:
        raise RuntimeError(f"Не удалось проверить владение Minecraft (HTTP {ent.status_code}).")
    ent_data = ent.json()
    items = ent_data.get("items", []) if isinstance(ent_data, dict) else []
    if not items:
        raise RuntimeError("Microsoft-аккаунт не подтвердил владение Minecraft Java Edition.")
    profile = requests.get("https://api.minecraftservices.com/minecraft/profile", headers={"Authorization": "Bearer " + mc_token}, timeout=TIMEOUT)
    if profile.status_code == 404:
        raise RuntimeError("У аккаунта ещё нет созданного профиля Minecraft Java Edition.")
    if not profile.ok:
        raise RuntimeError(f"Не удалось получить профиль Minecraft (HTTP {profile.status_code}).")
    pdata = profile.json()
    name, uuid = pdata.get("name"), pdata.get("id")
    if not name or not uuid:
        raise RuntimeError("Minecraft Services вернула неполный профиль игрока.")
    return name, uuid, mc_token, json.dumps(pdata, ensure_ascii=False)


def configured_client_id() -> str:
    """Return only the publisher-configured public application ID."""
    from config import MICROSOFT_CLIENT_ID
    from uuid import UUID
    try:
        value = UUID(MICROSOFT_CLIENT_ID.strip())
        if value.int == 0:
            raise ValueError("Empty application identity")
        return str(value)
    except (AttributeError, ValueError, TypeError) as exc:
        raise ValueError("Вход через Microsoft пока недоступен. Попробуйте позже.") from exc


def microsoft_login(client_id: str, timeout: int = 180) -> dict:
    client_id = (client_id or "").strip()
    if not client_id:
        raise ValueError("Не указан Microsoft Client ID.")
    verifier = _b64url(secrets.token_bytes(48))
    challenge = _b64url(hashlib.sha256(verifier.encode()).digest())
    state = secrets.token_urlsafe(32)
    result: dict = {}
    done = threading.Event()

    class CallbackHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            params = urllib.parse.parse_qs(parsed.query)
            if params.get("state", [""])[0] != state:
                self.send_response(400); self.end_headers(); self.wfile.write(b"Invalid OAuth state")
                return
            if params.get("error"):
                result["error"] = params.get("error_description", params["error"])[0]
            elif params.get("code"):
                result["code"] = params["code"][0]
            else:
                result["error"] = "Microsoft не вернула OAuth-код."
            body = "<html><meta charset='utf-8'><title>SPARKY LAUNCHER</title><body style='font:18px Arial;background:#eaf7ff;color:#17364d;text-align:center;padding:60px'><h2>SPARKY LAUNCHER</h2><p>Авторизация завершена. Можно вернуться в лаунчер.</p></body></html>".encode("utf-8")
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
            done.set()
        def log_message(self, *_): pass

    server = HTTPServer(("127.0.0.1", 0), CallbackHandler)
    server.timeout = 1
    port = server.server_address[1]
    redirect_uri = f"http://localhost:{port}"
    query = urllib.parse.urlencode({"client_id": client_id, "response_type": "code", "redirect_uri": redirect_uri,
        "response_mode": "query", "scope": SCOPES, "state": state, "code_challenge": challenge,
        "code_challenge_method": "S256", "prompt": "select_account"})
    auth_url = AUTHORITY + "/authorize?" + query
    if not webbrowser.open(auth_url):
        server.server_close()
        raise RuntimeError("Не удалось открыть браузер. Проверьте браузер Windows и повторите вход.")
    deadline = time.monotonic() + timeout
    try:
        while not done.is_set() and time.monotonic() < deadline:
            server.handle_request()
        if not done.is_set():
            raise TimeoutError("Время ожидания входа Microsoft истекло.")
    finally:
        server.server_close()
    if result.get("error"):
        raise RuntimeError("Microsoft OAuth: " + result["error"][:400])
    token = _exchange_code(client_id, result["code"], redirect_uri, verifier)
    ms_access = token.get("access_token")
    refresh = token.get("refresh_token")
    if not ms_access or not refresh:
        raise RuntimeError("Microsoft не вернула access/refresh token. Проверьте разрешение offline_access в приложении.")
    name, uuid, mc_token, profile_json = _minecraft_exchange(ms_access)
    store_credentials(name, mc_token, uuid)
    store_secret("microsoft_refresh", name, refresh)
    store_secret("microsoft_client_id", name, client_id)
    accounts_path = Path(GAME_DIR) / "accounts.json"
    try:
        accounts = json.loads(accounts_path.read_text(encoding="utf-8"))
        if not isinstance(accounts, dict): accounts = {}
    except (OSError, ValueError): accounts = {}
    accounts[name] = {"username": name, "uuid": uuid, "type": "microsoft", "profile": json.loads(profile_json), "last_login": int(time.time()), "minecraft_token_expires_at": int(time.time()) + int(mc.get("expires_in", 0))}
    tmp = accounts_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(accounts, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, accounts_path)
    return {"username": name, "uuid": uuid, "account_type": "microsoft"}


def list_microsoft_accounts() -> list[dict]:
    path = Path(GAME_DIR) / "accounts.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return [v for v in data.values() if isinstance(v, dict) and v.get("type") == "microsoft"]
    except (OSError, ValueError, AttributeError):
        return []


def remove_microsoft_account(username: str) -> None:
    path = Path(GAME_DIR) / "accounts.json"
    try: data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError): data = {}
    if isinstance(data, dict):
        data.pop(username, None)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)
    from secure_store import delete_credentials
    delete_credentials(username)
    for service in ("microsoft_refresh", "microsoft_client_id"):
        try: delete_secret(service, username)
        except Exception: pass


def get_valid_minecraft_credentials(username: str) -> dict:
    """Return a valid MC token, refreshing the Microsoft/Xbox chain when near expiry."""
    path = Path(GAME_DIR) / "accounts.json"
    try:
        accounts = json.loads(path.read_text(encoding="utf-8"))
        account = accounts.get(username, {}) if isinstance(accounts, dict) else {}
    except (OSError, ValueError):
        account = {}
    if account.get("type") != "microsoft":
        return {}
    from secure_store import load_credentials
    stored = load_credentials(username)
    if account.get("minecraft_token_expires_at", 0) > int(time.time()) + 120 and stored.get("access_token"):
        return {"access_token": stored["access_token"], "uuid": account.get("uuid", "")}
    refresh = load_secret("microsoft_refresh", username)
    client_id = load_secret("microsoft_client_id", username)
    if not refresh or not client_id:
        raise RuntimeError("Сессия Microsoft истекла. Повторно войдите в аккаунт.")
    response = requests.post(AUTHORITY + "/token", data={
        "client_id": client_id, "grant_type": "refresh_token", "refresh_token": refresh,
        "scope": SCOPES,
    }, timeout=TIMEOUT)
    if not response.ok:
        raise RuntimeError("Не удалось обновить Microsoft-сессию. Повторно войдите в аккаунт.")
    token = response.json()
    ms_access = token.get("access_token")
    if not ms_access:
        raise RuntimeError("Microsoft не вернула обновлённый access token.")
    name, uuid, mc_token, profile_json = _minecraft_exchange(ms_access)
    store_credentials(name, mc_token, uuid)
    if token.get("refresh_token"):
        store_secret("microsoft_refresh", name, token["refresh_token"])
    accounts[name] = {"username": name, "uuid": uuid, "type": "microsoft", "profile": json.loads(profile_json),
                      "last_login": int(time.time()), "minecraft_token_expires_at": int(time.time()) + int(token.get("expires_in", 0))}
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(accounts, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    return {"access_token": mc_token, "uuid": uuid}
