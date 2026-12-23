"""Validated service routes for the launcher workspace."""
import argparse


ORIGIN = "https://sparky-project.online"
ROUTES = {
    "home": "/",
    "login": "/project-telegram-login.html",
    "profile": "/project-pilot.html#profile",
    "friends": "/project-pilot.html#profile/community",
    "match": "/match.html",
    "messages": "/chats.html",
    "achievements": "/project-pilot.html#profile/game",
    "servers": "/monitoring.html",
    "market": "/project-pilot.html#market",
    "ai": "/ai.html",
    "notifications": "/project-pilot.html#notifications",
    "support": "/tools.html#help",
}


def project_url(service: str, server_id: int | None = None) -> str:
    if service == "server":
        if type(server_id) is not int or not 1 <= server_id <= 10**15:
            raise ValueError("Некорректный номер сервера")
        return f"{ORIGIN}/server/{server_id}"
    if service not in ROUTES or server_id is not None:
        raise ValueError("Неизвестный раздел Sparky Project")
    return ORIGIN + ROUTES[service]


def open_from_arguments(args: list[str], open_page) -> int:
    parser = argparse.ArgumentParser(description="Открыть раздел Sparky Project в Лаунчере")
    parser.add_argument("--service", required=True, choices=[*ROUTES, "server"])
    parser.add_argument("--server-id", type=int)
    options = parser.parse_args(args)
    try:
        target = project_url(options.service, options.server_id)
    except ValueError as exc:
        parser.error(str(exc))
    return 0 if open_page(target, options.service) else 1

