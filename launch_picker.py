"""Compact launch choices with stable keys; UI labels are not identities."""
from dataclasses import dataclass
import re

LOADERS = {
    "vanilla": "Vanilla",
    "fabric": "Fabric",
    "forge": "Forge",
    "neoforge": "NeoForge",
    "quilt": "Quilt",
}
VERSION = re.compile(r"1\.\d{1,2}(?:\.\d{1,3})?$")


@dataclass(frozen=True)
class Choice:
    key: str
    title: str
    subtitle: str = ""
    selected: bool = False


def short_label(value, length):
    value = str(value).strip()
    return value if len(value) <= length else value[:length-1].rstrip() + "…"


def filter_rows(rows, query):
    tokens = str(query).casefold().split()
    return [row for row in rows if all(
        token in (row.title + " " + row.subtitle + " " + row.key).casefold()
        for token in tokens)]


def loader_rows():
    return [Choice(key, title, "Обычная версия без модов" if key == "vanilla"
                   else "Загрузчик модов") for key, title in LOADERS.items()]


def profile_rows(profiles, default_version, default_loader, active=""):
    rows = [Choice("", f"{LOADERS.get(default_loader, default_loader)} {default_version}",
                   "Стандартная сборка", not active)]
    for item in profiles:
        if not isinstance(item, dict):
            continue
        key = item.get("id")
        version = str(item.get("minecraft_version", ""))
        loader = item.get("loader")
        if not isinstance(key, str) or not key or loader not in LOADERS or not VERSION.fullmatch(version):
            continue
        title = f"{LOADERS[loader]} {version}"
        name = str(item.get("name") or key)
        subtitle = "Серверная сборка" if name == key and key.startswith("server-") else (
            "Быстрая сборка" if name == key and key.startswith("quick-") else name)
        rows.append(Choice(key, title, subtitle, key == active))
    # Only add a short discriminator when names and versions are identical.
    # This keeps visually identical custom profiles selectable without guessing.
    from collections import Counter
    duplicates = Counter((row.title, row.subtitle) for row in rows)
    rows = [Choice(row.key, row.title,
                   row.subtitle + " · " + row.key if duplicates[(row.title, row.subtitle)] > 1 else row.subtitle,
                   row.selected) for row in rows]
    rows[1:] = sorted(rows[1:], key=lambda row: (
        tuple(int(n) for n in row.title.split()[-1].split(".")),
        row.title.casefold(), row.subtitle.casefold()), reverse=True)
    return rows


def release_rows(entries, default_version):
    versions = {default_version} if VERSION.fullmatch(default_version) else set()
    for entry in entries:
        if isinstance(entry, dict) and entry.get("type") == "release":
            version = entry.get("id")
            if isinstance(version, str) and VERSION.fullmatch(version):
                versions.add(version)
    return [Choice(version, f"Версия {version}", "Minecraft Java Edition")
            for version in sorted(versions, key=lambda x: tuple(map(int, x.split("."))), reverse=True)]


def server_rows(local, public, active=""):
    from server_version import parse_server_address
    def identity(address):
        try:
            return parse_server_address(address)
        except ValueError:
            return None
    data = {}
    for item in public:
        if not isinstance(item, dict):
            continue
        ident = identity(item.get("address"))
        if ident:
            data[ident] = dict(item, favorite=False)
    for item in local:
        if not isinstance(item, dict):
            continue
        ident = identity(item.get("address"))
        if ident:
            data[ident] = {**data.get(ident, {}), **item}
    active_id = identity(active)
    if active_id and active_id not in data:
        data[active_id] = {"name": active, "address": active, "favorite": False}
    rows = [Choice("", "Без сервера", "Одиночная игра или ручное подключение", not active)]
    for ident, item in sorted(data.items(), key=lambda pair: (
            not bool(pair[1].get("favorite")), str(pair[1].get("name", "")).casefold(), pair[0])):
        address = str(item["address"]).strip()
        name = str(item.get("name") or address)
        details = [address]
        version = item.get("version")
        if isinstance(version, str) and version:
            details.append(short_label(version, 50))
        if item.get("online") is True:
            details.append(f"{item.get('players_online', '?')}/{item.get('players_max', '?')} онлайн")
        elif item.get("online") is False:
            details.append("Оффлайн")
        if item.get("favorite"):
            name = "★ " + name
        rows.append(Choice(address, name, " · ".join(details), ident == active_id))
    return rows


def ensure_quick_profile(version, loader, default_version, default_loader, ram_gb):
    from pathlib import Path
    from profile_manager import list_profiles, create_profile, _is_reparse_point, PROFILE_ROOT
    if not isinstance(version, str) or not VERSION.fullmatch(version) or loader not in LOADERS:
        raise ValueError("Некорректная версия или загрузчик")
    if version == default_version and loader == default_loader:
        return ""
    slug = "quick-" + version.replace(".", "-") + "-" + loader
    profile = next((p for p in list_profiles() if p["id"] == slug), None)
    if profile is None:
        profile = create_profile(slug, version, loader, ram_gb)
    root = PROFILE_ROOT / slug
    game = root / ".minecraft"
    if (profile.get("minecraft_version") != version or profile.get("loader") != loader or
            _is_reparse_point(root) or _is_reparse_point(game) or not game.is_dir() or
            Path(profile["game_dir"]).resolve() != game.resolve()):
        raise ValueError("Конфликт или повреждение быстрой сборки")
    return slug


def open_picker(parent, title, rows, on_select, *, action_text=None, action=None, notice=""):
    """Non-blocking, searchable picker with a bounded number of rendered widgets."""
    import customtkinter as ctk
    window = ctk.CTkToplevel(parent)
    window.title(title)
    window.geometry("510x510")
    window.minsize(420, 400)
    window.configure(fg_color="#F4FAFE")
    window.transient(parent)
    state = {"rows": list(rows)}
    ctk.CTkLabel(window, text=title, font=("Arial", 19, "bold"),
                 text_color="#24577D").pack(anchor="w", padx=18, pady=(14, 6))
    search = ctk.CTkEntry(window, placeholder_text="Поиск…", height=38, corner_radius=9, border_color="#D4E7F2", fg_color="#FFFFFF", text_color="#17364D")
    search.pack(fill="x", padx=16, pady=(0, 7))
    info = ctk.CTkLabel(window, text=notice, text_color="#58788F", wraplength=435, justify="left")
    info.pack(fill="x", padx=16)
    listing = ctk.CTkScrollableFrame(window, fg_color="#FFFFFF", corner_radius=12)
    listing.pack(fill="both", expand=True, padx=14, pady=8)
    count = ctk.CTkLabel(window, text="", text_color="#58788F")
    count.pack(anchor="w", padx=17)

    def close():
        if window.winfo_exists():
            window.destroy()

    def select(item):
        close()
        on_select(item)

    def render(*_):
        if not window.winfo_exists():
            return
        for child in listing.winfo_children():
            child.destroy()
        matches = filter_rows(state["rows"], search.get())
        count.configure(text=f"Показано {min(len(matches), 80)} из {len(matches)}" +
                        (" · уточните поиск" if len(matches) > 80 else ""))
        if not matches:
            ctk.CTkLabel(listing, text="Ничего не найдено", text_color="#58788F").pack(pady=18)
        for item in matches[:80]:
            card = ctk.CTkFrame(listing, fg_color="#C8E8FA" if item.selected else "#F4FAFE", corner_radius=9)
            card.pack(fill="x", padx=4, pady=3)
            button = ctk.CTkButton(card,
                text=("✓  " if item.selected else "") + short_label(item.title, 54),
                height=34, anchor="w", corner_radius=8, font=("Arial", 13, "bold"),
                fg_color="transparent",
                hover_color="#D0ECFC", text_color="#17364D",
                command=lambda choice=item: select(choice))
            button.pack(fill="x", padx=4, pady=(4, 0))
            if item.subtitle:
                ctk.CTkLabel(card, text=short_label(item.subtitle, 110), anchor="w",
                    text_color="#58788F", wraplength=380, justify="left").pack(fill="x", padx=12, pady=(0, 4))

    def set_rows(new_rows, new_notice=""):
        if not window.winfo_exists():
            return
        state["rows"] = list(new_rows)
        info.configure(text=new_notice)
        render()

    footer = ctk.CTkFrame(window, fg_color="transparent")
    footer.pack(fill="x", padx=14, pady=(4, 12))
    ctk.CTkButton(footer, text="Закрыть", width=95, fg_color="#D9F0FF",
                   text_color="#24577D", hover_color="#C5E5FA", command=close).pack(side="right")
    if action_text and action:
        def run_action():
            close()
            action()
        ctk.CTkButton(footer, text=action_text, command=run_action).pack(side="left")
    search.bind("<KeyRelease>", render)
    window.bind("<Escape>", lambda _event: close())
    window.protocol("WM_DELETE_WINDOW", close)
    render()
    def activate():
        if not window.winfo_exists():
            return
        if not window.winfo_viewable():
            window.after(40, activate)
            return
        window.grab_set()
        search.focus_set()
    window.after(40, activate)
    return window, set_rows
