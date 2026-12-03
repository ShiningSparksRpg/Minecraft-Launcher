"""Native operating system credential storage for Minecraft account secrets.

The launcher deliberately fails closed on unsupported credential backends. It
never falls back to writing access tokens into a plaintext JSON file.
"""
from __future__ import annotations
import os

SERVICE = "SPARKY_LAUNCHER_MINECRAFT"


def _backend():
    import sys
    try:
        import keyring

        if os.name == "nt":
            from keyring.backends.Windows import WinVaultKeyring
            backend = WinVaultKeyring()
        elif sys.platform == "darwin":
            from keyring.backends.macOS import Keyring
            backend = Keyring()
        elif sys.platform.startswith("linux"):
            from keyring.backends.SecretService import Keyring
            backend = Keyring()
        else:
            raise RuntimeError("Неподдерживаемая ОС.")

        if backend.priority <= 0:
            raise RuntimeError("Хранилище недоступно.")

        keyring.set_keyring(backend)
        return keyring

    except Exception as exc:
        raise RuntimeError(
            "Защищённое хранилище аккаунтов недоступно."
        ) from exc


def store_secret(service: str, username: str, value: str) -> None:
    if not service or not username or not value:
        raise ValueError("Для сохранения секрета нужны service, username и value.")
    _backend().set_password(SERVICE + "_" + service, username, value)


def load_secret(service: str, username: str) -> str:
    return _backend().get_password(SERVICE + "_" + service, username) or ""


def delete_secret(service: str, username: str) -> None:
    keyring = _backend()
    try:
        keyring.delete_password(SERVICE + "_" + service, username)
    except keyring.errors.PasswordDeleteError:
        pass


def store_credentials(username: str, access_token: str, uuid: str = "") -> None:
    if not username or not access_token:
        raise ValueError("Для сохранения учётных данных нужны имя пользователя и токен.")
    keyring = _backend()
    keyring.set_password(SERVICE, username, access_token)
    if uuid:
        keyring.set_password(SERVICE + "_UUID", username, uuid)


def load_credentials(username: str) -> dict:
    keyring = _backend()
    return {
        "access_token": keyring.get_password(SERVICE, username) or "",
        "uuid": keyring.get_password(SERVICE + "_UUID", username) or "",
    }


def delete_credentials(username: str) -> None:
    keyring = _backend()
    for service in (SERVICE, SERVICE + "_UUID"):
        try:
            keyring.delete_password(service, username)
        except keyring.errors.PasswordDeleteError:
            pass
