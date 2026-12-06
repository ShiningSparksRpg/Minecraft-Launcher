"""Minecraft installation and launch engine for SparkyLauncher.

Supports isolated named profiles while retaining the legacy default installation.
"""
from __future__ import annotations
import os
import re
import hashlib
import subprocess
from pathlib import Path

import requests
import minecraft_launcher_lib as mclib
from config import GAME_VERSION, MODLOADER, SERVER_HOST, GITHUB_RELEASE_API, RESOURCEPACK_NAME, GAME_DIR, validate_nickname
from features import analyze_latest_crash
from java_runtime import find_java
from profile_manager import list_profiles

_INSTALLED_VERSION_CACHE: dict[tuple, str] = {}
MAX_INSTALLED_VERSION_CACHE = 64


def get_file_sha256(filepath):
    if not os.path.isfile(filepath):
        return None
    digest = hashlib.sha256()
    with open(filepath, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().lower()


def get_available_versions():
    """Return Mojang version manifest entries in launcher-friendly form."""
    versions = mclib.utils.get_version_list()
    return [v for v in versions if isinstance(v, dict) and v.get("id")]


def _installed_version_id(game_dir: str, minecraft_version: str, loader: str) -> str:
    """Cache version discovery while the versions directory inventory is unchanged."""
    versions_dir = Path(game_dir).expanduser() / "versions"
    try:
        if versions_dir.is_symlink() or not versions_dir.is_dir():
            signature = None
        else:
            signature = (
                versions_dir.stat().st_mtime_ns,
                tuple(sorted(
                    item.name.casefold() for item in versions_dir.iterdir()
                    if item.is_dir() and not item.is_symlink()
                )),
            )
    except OSError:
        signature = None
    try:
        root_key = str(Path(game_dir).expanduser().resolve())
    except OSError:
        root_key = str(Path(game_dir).expanduser())
    key = (root_key, str(minecraft_version), str(loader), signature)
    if key in _INSTALLED_VERSION_CACHE:
        return _INSTALLED_VERSION_CACHE[key]

    try:
        candidates = mclib.utils.get_installed_versions(game_dir)
    except Exception:
        candidates = []
    found = ""
    for item in candidates:
        version_id = item.get("id", "") if isinstance(item, dict) else ""
        if not re.search(r"(?<![0-9.])" + re.escape(minecraft_version) + r"(?![0-9.])", version_id):
            continue
        low = version_id.lower()
        if loader == "vanilla" and low == minecraft_version.lower():
            found = version_id
            break
        if loader == "fabric" and "fabric-loader" in low:
            found = version_id
            break
        if loader == "forge" and "forge" in low and "neoforge" not in low and "neo-forge" not in low:
            found = version_id
            break
        if loader == "neoforge" and ("neoforge" in low or "neo-forge" in low):
            found = version_id
            break
        if loader == "quilt" and "quilt" in low:
            found = version_id
            break
    # Never cache a failed scan: a partially installed version may finish
    # writing its metadata without creating a new versions directory.
    if found:
        if len(_INSTALLED_VERSION_CACHE) >= MAX_INSTALLED_VERSION_CACHE:
            _INSTALLED_VERSION_CACHE.clear()
        _INSTALLED_VERSION_CACHE[key] = found
    return found


def _call_loader_installer(installer, minecraft_version: str, game_dir: str,
                           callbacks: dict, java_path: str) -> None:
    """Pass only supported optional arguments across launcher-lib versions."""
    import inspect
    try:
        parameters = inspect.signature(installer).parameters
    except (TypeError, ValueError):
        parameters = {}
    kwargs = {}
    if not parameters or "callback" in parameters:
        kwargs["callback"] = callbacks
    if not parameters or "java" in parameters:
        kwargs["java"] = java_path
    installer(minecraft_version, game_dir, **kwargs)


def _install_game(minecraft_version: str, loader: str, game_dir: str, callbacks: dict, java_path: str) -> str:
    game_root = Path(game_dir).expanduser()
    if game_root.is_symlink():
        raise RuntimeError("Игровая папка является символической ссылкой.")
    game_root.mkdir(parents=True, exist_ok=True)
    java_file = Path(java_path).expanduser()
    if java_file.is_symlink() or not java_file.is_file():
        raise RuntimeError("Java для установки загрузчика не найдена или путь небезопасен.")
    java_path = str(java_file.resolve())
    callbacks["setStatus"](f"Подготовка Minecraft {minecraft_version} ({loader})...")
    try:
        if loader == "vanilla":
            mclib.install.install_minecraft_version(minecraft_version, str(game_root), callback=callbacks)
        elif loader in ("neoforge", "quilt") and getattr(mclib, "mod_loader", None) is not None:
            # The unified API returns the actual installed ID (NeoForge IDs need not contain the Minecraft release).
            version_id = mclib.mod_loader.get_mod_loader(loader).install(
                minecraft_version, str(game_root), callback=callbacks, java=java_path)
            if not isinstance(version_id, str) or not re.fullmatch(r"[A-Za-z0-9_.+\\-]+", version_id) or version_id in (".", ".."):
                raise RuntimeError("Установщик вернул некорректный идентификатор версии.")
            if not any(isinstance(item, dict) and item.get("id") == version_id
                       for item in mclib.utils.get_installed_versions(str(game_root))):
                raise RuntimeError("Установщик не создал ожидаемый профиль Minecraft.")
            return version_id
        elif loader == "fabric":
            _call_loader_installer(mclib.fabric.install_fabric, minecraft_version, str(game_root), callbacks, java_path)
        elif loader == "forge":
            forge_version = mclib.forge.find_forge_version(minecraft_version)
            if not forge_version:
                raise RuntimeError(f"Для Minecraft {minecraft_version} не найдена совместимая версия Forge.")
            mclib.forge.install_forge_version(forge_version, str(game_root), callback=callbacks, java=java_path)
        elif loader == "neoforge":
            module = getattr(mclib, "neoforge", None)
            installer = (getattr(module, "install_neoforge", None) or
                         getattr(module, "install_neoforge_version", None))
            if not callable(installer):
                raise RuntimeError("Установщик NeoForge недоступен. Обновите minecraft-launcher-lib.")
            _call_loader_installer(installer, minecraft_version, str(game_root), callbacks, java_path)
        elif loader == "quilt":
            module = getattr(mclib, "quilt", None)
            installer = (getattr(module, "install_quilt", None) or
                         getattr(module, "install_quilt_loader", None))
            if not callable(installer):
                raise RuntimeError("Установщик Quilt недоступен. Обновите minecraft-launcher-lib.")
            _call_loader_installer(installer, minecraft_version, str(game_root), callbacks, java_path)
        else:
            raise ValueError(f"Неизвестный загрузчик: {loader}")
    except Exception as exc:
        if isinstance(exc, (ValueError, RuntimeError)) and str(exc).startswith(("Для Minecraft", "Установщик", "Неизвестный")):
            raise
        raise RuntimeError(f"Не удалось установить {loader} для Minecraft {minecraft_version}: {exc}") from exc

    version_id = _installed_version_id(str(game_root), minecraft_version, loader)
    if not version_id:
        raise RuntimeError(f"Установка завершилась, но профиль {loader} для Minecraft {minecraft_version} не найден. Проверьте лог установки.")
    return version_id


def _resolve_profile(config_data: dict):
    profile_id = config_data.get("active_game_profile")
    if not profile_id:
        return GAME_VERSION, MODLOADER, GAME_DIR, config_data.get("ram_gb", 4), ""
    profile = next((p for p in list_profiles() if p["id"] == profile_id), None)
    if not profile:
        raise RuntimeError("Выбранная игровая сборка не найдена. Выберите её заново в разделе «Аккаунты».")
    return (profile["minecraft_version"], profile["loader"], profile["game_dir"],
            profile.get("ram_gb", config_data.get("ram_gb", 4)), profile.get("java_path", ""))


def run_minecraft(config_data, callbacks, finish_callback):
    """Install/verify selected profile and launch Minecraft in its own directory."""
    stage = "Проверка профиля"
    try:
        nickname = config_data.get("active_nick", "")
        if not validate_nickname(nickname):
            raise ValueError("Некорректный игровой ник. Используйте 3–16 латинских букв, цифр или _.")

        minecraft_version, loader, game_dir, requested_ram, profile_java = _resolve_profile(config_data)
        if not re.fullmatch(r"\d{1,2}\.\d{1,2}(?:\.\d{1,3})?", str(minecraft_version)):
            raise ValueError("Некорректная версия Minecraft в выбранной сборке.")
        target_server = str(config_data.get("selected_server_host") or "").strip()
        if target_server:
            from server_version import server_profile_id
            server_profile_id(target_server, minecraft_version, loader)
        # Refuse an impossible launch before downloading large game files.
        import psutil
        from memory_manager import calculate_ram

        stage = "Проверка свободной памяти"
        initial_memory = psutil.virtual_memory()
        calculate_ram(requested_ram, initial_memory.available, initial_memory.total)
        from recovery_manager import _is_reparse
        stage = "Проверка игровой папки"
        root = Path(game_dir).expanduser()
        if _is_reparse(root):
            raise RuntimeError("Игровая папка является ссылкой или junction.")
        for name in ("versions", "libraries", "assets", "logs", "runtime", "mods"):
            if _is_reparse(root / name):
                raise RuntimeError(f"Папка {name} является ссылкой или junction.")
        os.makedirs(game_dir, exist_ok=True)

        from java_runtime import required_java_for_version
        from runtime_install import read_java_spec, ensure_runtime
        stage = "Требования Java"
        java_spec = read_java_spec(minecraft_version, game_dir)
        required_java = java_spec[1] if java_spec else required_java_for_version(minecraft_version)
        stage = "Поиск Java"
        java_path, java_version = None, None
        if profile_java and os.path.isfile(profile_java):
            from java_runtime import java_major
            custom_major = java_major(profile_java)
            if custom_major == required_java:
                java_path, java_version = profile_java, custom_major
        if not java_path:
            java_path, java_version = find_java(required_java, required_java)
        if not java_path:
            java_path, java_version = ensure_runtime(
                minecraft_version, game_dir, java_spec[1] if java_spec else None, callbacks, mclib
            )

        stage = "Установка Minecraft и загрузчика"
        target_version = _installed_version_id(game_dir, minecraft_version, loader)
        if not target_version:
            target_version = _install_game(minecraft_version, loader, game_dir, callbacks, java_path)

        # Memory pressure may change during installation, so check again.
        stage = "Проверка свободной памяти"
        memory = psutil.virtual_memory()
        requested_mb, ram_mb = calculate_ram(
            requested_ram,
            memory.available,
            memory.total
        )

        ram_gb = round(ram_mb / 1024, 2)

        if ram_mb < 2048:
            callbacks["setStatus"](f"Облегчённый режим: {ram_mb} МБ Java. Возможны задержки и вылеты тяжёлых сборок.")
        elif ram_mb < requested_mb:
            callbacks["setStatus"](
                f"RAM ограничена: {ram_mb} из {requested_mb} МБ. "
                "Недостаточно свободной памяти."
            )
        else:
            callbacks["setStatus"](
                f"Выделено памяти: {ram_mb} МБ"
            )


        callbacks["setStatus"](f"Подготовка {minecraft_version} · {loader} · Java {java_version}...")
        stage = "Авторизация"
        stored_uuid = ""
        access_token = ""
        try:
            from microsoft_auth import get_valid_minecraft_credentials
            credentials = get_valid_minecraft_credentials(nickname)
            stored_uuid = credentials.get("uuid", "")
            access_token = credentials.get("access_token", "")
        except Exception as auth_error:
            # A registered Microsoft account must not silently downgrade to offline mode.
            from microsoft_auth import list_microsoft_accounts
            if any(item.get("username") == nickname for item in list_microsoft_accounts()):
                raise RuntimeError(f"Не удалось обновить авторизацию Microsoft: {auth_error}") from auth_error
            try:
                from secure_store import load_credentials
                credentials = load_credentials(nickname)
                stored_uuid = credentials.get("uuid", "")
                access_token = credentials.get("access_token", "")
            except Exception:
                # Local/offline profiles remain usable; premium auth is never faked.
                pass
        # Installation may have supplied more accurate Java requirements.
        stage = "Проверка Java перед запуском"
        installed_spec = read_java_spec(minecraft_version, game_dir)
        expected_java = installed_spec[1] if installed_spec else java_version
        from java_runtime import java_major as verify_java_major
        if (not java_path or not Path(java_path).is_file() or
                java_version != expected_java or verify_java_major(str(java_path)) != expected_java):
            java_path, java_version = ensure_runtime(
                minecraft_version, game_dir, expected_java, callbacks, mclib
            )

        java_path = str(Path(java_path).resolve())

        if not Path(java_path).is_file():
            raise RuntimeError("Исполняемый файл Java не найден.")

        # Explicit opt-in is scoped to the selected instance, not all Minecraft profiles.
        ui_root = str(Path(game_dir).resolve())
        ui_profiles = config_data.get("sparky_ui_profiles", {})
        ui_enabled = isinstance(ui_profiles, dict) and ui_profiles.get(ui_root) is True
        if ui_enabled and minecraft_version == "1.21.11" and loader == "fabric":
            stage = "Подготовка Sparky UI"
            from config import resource_path
            from sparky_ui_install import bundled_ui
            from ice_pack import install_pack_verified, PACK_NAME
            from sparky_ui_pack import set_pack_active, recorded_legacy_digest, validate_legacy_activation
            bundle = resource_path("sparky-ui-bundle")
            records = config_data.get("sparky_pack_digests", {})
            previous = records.get(str(Path(game_dir).resolve() / "resourcepacks" / PACK_NAME)) if isinstance(records, dict) else None
            legacy_digest = recorded_legacy_digest(game_dir, records)
            validate_legacy_activation(game_dir, legacy_digest)
            bundled_ui(game_dir, minecraft_version, loader, bundle)
            target, digest = install_pack_verified(
                game_dir, minecraft_version, expected_previous_sha256=previous)
            remember = callbacks.get("rememberPack")
            if callable(remember):
                remember(str(target), digest)
            set_pack_active(game_dir, True, expected_legacy_sha256=legacy_digest)
        else:
            ui_enabled = False

        stage = "Диагностика модов"
        mod_warnings = []
        try:
            from mod_diagnostics import inspect_mods
            mod_warnings = inspect_mods(game_dir, loader)
        except (OSError, ValueError):
            mod_warnings = [("mods", "Не удалось выполнить диагностику модов")]
        # Warnings are advisory: do not remove or disable user mods.
        if mod_warnings:
            callbacks["setStatus"](f"Моды: обнаружено предупреждений — {len(mod_warnings)}")

        options = {
            "username": nickname,
            "uuid": stored_uuid,
            "token": access_token,
            "jvmArguments": [f"-Xmx{ram_mb}M", "-Xms512M"],
            "executablePath": java_path,
        }
        if target_server:
            options["quickPlayMultiplayer"] = target_server

        from resourcepack_manager import is_official_server, activate_pack, ensure_resourcepack
        if minecraft_version == "1.21.11" and is_official_server(target_server, SERVER_HOST):
            stage = "Установка ресурспака"
            ensure_resourcepack(game_dir, callbacks)
        else:
            stage = "Настройка ресурспаков"
            activate_pack(game_dir, enabled=False)

        # Resource preparation and account refresh can take time. Recalculate
        # immediately before command creation, not only before installation.
        stage = "Проверка свободной памяти"
        final_memory = psutil.virtual_memory()
        _, final_ram_mb = calculate_ram(requested_ram, final_memory.available, final_memory.total)
        ram_mb = min(ram_mb, final_ram_mb)
        ram_gb = round(ram_mb / 1024, 2)
        options["jvmArguments"] = [f"-Xmx{ram_mb}M", "-Xms512M"]
        if ram_mb < 2048:
            callbacks["setStatus"](f"Запуск с ограниченной памятью: {ram_mb} МБ Java. Возможны задержки.")

        callbacks["setMax"](100)
        callbacks["setProgress"](100)
        callbacks["setStatus"](f"Запуск Minecraft {minecraft_version}...")
        stage = "Формирование команды Minecraft"
        game_dir = str(Path(game_dir).resolve())
        command = mclib.command.get_minecraft_command(target_version, game_dir, options)

        if not command:
            raise RuntimeError("Получена пустая команда запуска.")

        command = list(command)
        command[0] = java_path

        if not Path(command[0]).is_file():
            raise RuntimeError("Java executable not found.")

        if not Path(game_dir).is_dir():
            raise RuntimeError("Рабочая папка Minecraft не найдена.")

        startupinfo = None
        popen_options = {}
        if os.name == "nt":
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            popen_options["startupinfo"] = startupinfo
            popen_options["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)

        log_dir = Path(game_dir) / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        log_path = log_dir / "sparky-launcher-latest.log"
        with log_path.open("w", encoding="utf-8") as log:
            log.write(f"Sparky Launcher\nMinecraft: {minecraft_version}\nLoader: {loader}\nJava: {java_version}\nRAM: {ram_mb} MiB ({ram_gb} GiB)\nProfile directory: {game_dir}\n")
        with log_path.open("a", encoding="utf-8", errors="replace") as game_log:
            stage = "Запуск процесса Java"
            game_log.write(f"Java executable: {java_path}\n")
            for filename, reason in mod_warnings[:100]:
                clean_filename = str(filename).replace("\r", " ").replace("\n", " ")[:255]
                clean_reason = str(reason).replace("\r", " ").replace("\n", " ")[:500]
                game_log.write(f"Mod warning: {clean_filename}: {clean_reason}\n")
            game_log.flush()
            bridge = None
            try:
                env = os.environ.copy()
                env.pop("SPARKY_FRIENDS_PORT", None)
                env.pop("SPARKY_FRIENDS_TOKEN", None)
                if (minecraft_version == "1.21.11" and loader == "fabric"
                        and ui_enabled
                        and callable(callbacks.get("openFriends"))):
                    from sparky_ui_bridge import FriendsBridge
                    bridge = FriendsBridge(callbacks["openFriends"])
                    env.update(bridge.environment())
                proc = subprocess.Popen(
                    command,
                    executable=java_path,
                    cwd=game_dir,
                    stdout=game_log,
                    stderr=subprocess.STDOUT,
                    env=env,
                    **popen_options
                )
                callbacks["setStatus"](f"Minecraft {minecraft_version} запущен. Приятной игры!")
                return_code = proc.wait()
            finally:
                if bridge is not None:
                    bridge.close()
        # A launched process is not proof of a successful multiplayer connection.
        # Save history only when the client log contains an explicit join marker.
        if target_server:
            from connection_history import record_confirmed_connection
            try:
                record_confirmed_connection(
                    Path(game_dir) / "connection_history.json",
                    address=target_server,
                    nickname=nickname,
                    version=minecraft_version,
                    loader=loader,
                    log_path=log_path,
                )
            except OSError:
                # A nonessential history write must not mask the game exit status.
                pass
        if return_code:
            from crash_analyzer import analyze_launch_log
            findings = analyze_launch_log(log_path)
            advice = findings[0]["advice"]
            # Write only known diagnostic messages, not the command or credentials.
            with log_path.open("a", encoding="utf-8") as diagnostic:
                diagnostic.write(f"\nExit code: {return_code}\n")
                for finding in findings:
                    diagnostic.write(f"Diagnosis: {finding['category']}: {finding['advice']}\n")
            callbacks["setStatus"](f"Игра завершилась с кодом {return_code}. {advice}")
        else:
            callbacks["setStatus"]("Готов к запуску")
    except Exception as exc:
        import traceback
        import datetime
        try:
            diagnostic_dir = Path(GAME_DIR) / "logs"
            diagnostic_dir.mkdir(parents=True, exist_ok=True)
            frames = traceback.extract_tb(exc.__traceback__)
            with (diagnostic_dir / "launch-error.log").open("a", encoding="utf-8") as diagnostic:
                diagnostic.write(
                    f"\n{datetime.datetime.now().isoformat()}\n"
                    f"Stage: {stage}\n"
                    f"Error type: {type(exc).__name__}\n"
                    f"WinError: {getattr(exc, 'winerror', None)}\n"
                )
                from memory_manager import InsufficientMemoryError
                if isinstance(exc, InsufficientMemoryError):
                    diagnostic.write(
                        f"Memory available MiB: {exc.available_mib}\n"
                        f"Memory reserve MiB: {exc.reserve_mib}\n"
                        f"Memory minimum game MiB: {exc.minimum_mib}\n"
                        f"Memory shortfall MiB: {exc.shortfall_mib}\n"
                    )
                for frame in frames:
                    diagnostic.write(
                        f"{Path(frame.filename).name}:{frame.lineno} {frame.name}\n"
                    )
        except Exception:
            pass
        from memory_manager import InsufficientMemoryError
        if isinstance(exc, InsufficientMemoryError):
            callbacks["setStatus"](str(exc))
        elif stage == "Проверка свободной памяти" and isinstance(exc, RuntimeError):
            callbacks["setStatus"]("Не удалось проверить свободную память. Закройте лишние программы и повторите запуск.")
        else:
            callbacks["setStatus"](f"Ошибка: {stage} — {type(exc).__name__} ({getattr(exc, 'winerror', '')})")
    finally:
        finish_callback()
