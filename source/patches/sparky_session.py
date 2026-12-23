"""Only persist the authenticated, expiring Sparky ID cookie in the OS vault."""
import hashlib
import json
import os
import re
import time

import secure_store
from config import GAME_DIR
from project_services import ORIGIN

NAME = "minecraft_monitor.sid"
HOST = "sparky-project.online"
SERVICE = "SPARKY_ID_V1"
# Separate installations using different data profiles, not different app versions.
PROFILE = hashlib.sha256(os.path.normcase(os.path.abspath(GAME_DIR)).encode()).hexdigest()
SIGNED = re.compile(r"s%3A[A-Za-z0-9_-]{32}\.(?:[A-Za-z0-9]|%2B|%2F){43}", re.I)


def valid(value, expires):
    return (ORIGIN == "https://" + HOST and isinstance(value, str) and SIGNED.fullmatch(value)
            and type(expires) is int and time.time() < expires <= time.time() + 7 * 86400 + 300)


def current(http):
    for c in http.cookies:
        if (c.name == NAME and c.domain == HOST and not c.domain_specified and c.path == "/"
                and c.secure and c.has_nonstandard_attr("HttpOnly") and valid(c.value, c.expires)):
            return c


def forget():
    secure_store.delete_secret(SERVICE, PROFILE)


def remember(http, account):
    cookie = current(http)
    if cookie is None:
        forget()
        return False
    secure_store.store_secret(SERVICE, PROFILE, json.dumps([account.id, cookie.value, cookie.expires]))
    return True


def restore_cookie(http):
    raw = secure_store.load_secret(SERVICE, PROFILE)
    if not raw:
        return None
    try:
        entry = json.loads(raw)
        if isinstance(entry, list) and len(entry) == 3:
            owner, value, expires = entry
            if isinstance(owner, str) and re.fullmatch(r"[1-9][0-9]{0,19}", owner) and valid(value, expires):
                from requests.cookies import create_cookie
                cookie = create_cookie(NAME, value, domain=HOST, path="/", secure=True, expires=expires,
                                       discard=False, rest={"HttpOnly": None, "SameSite": "Lax"})
                cookie.domain_specified = False
                http.cookies.set_cookie(cookie)
                return owner
    except (ValueError, TypeError):
        pass
    forget()
    return None
