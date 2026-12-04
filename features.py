import os
import glob
import shutil
import time
import xml.etree.ElementTree as ET
import requests
from bs4 import BeautifulSoup
from config import GAME_DIR, GAME_VERSION


# --- 1. ДИАГНОСТИКА И ПОЧИНКА КЛИЕНТА ---
def repair_client_files(game_dir=None):
    """Move system directories into a recoverable backup; never remove worlds."""
    from pathlib import Path
    from uuid import uuid4
    from recovery_manager import _is_reparse

    root = Path(game_dir or GAME_DIR).expanduser()
    if _is_reparse(root) or not root.is_dir():
        raise ValueError("Игровая папка отсутствует или небезопасна.")
    backup_parent = root / "repair-backups"
    if _is_reparse(backup_parent):
        raise ValueError("Папка резервных копий является ссылкой или junction.")
    sources = []
    # Validate all sources before moving any of them.
    for name in ("assets", "libraries", "versions"):
        target = root / name
        if _is_reparse(target):
            raise ValueError(f"Папка {name} является ссылкой или junction.")
        if target.exists():
            if not target.is_dir():
                raise ValueError(f"Путь {name} не является папкой.")
            sources.append(target)
    if not sources:
        return None
    backup = backup_parent / uuid4().hex
    backup.mkdir(parents=True, exist_ok=False)
    moved = []
    try:
        for target in sources:
            destination = backup / target.name
            # Same-volume rename, not a recursive copy or deletion.
            os.rename(target, destination)
            moved.append((target, destination))
    except OSError as exc:
        failed = []
        for original, saved in reversed(moved):
            try:
                if original.exists() or _is_reparse(original):
                    raise OSError("Original path is occupied")
                os.rename(saved, original)
            except OSError:
                failed.append(original.name)
        if failed:
            raise RuntimeError(f"Ремонт прерван; резервные файлы сохранены в {backup}. Не удалось вернуть: {', '.join(failed)}") from exc
        backup.rmdir()
        raise
    return backup



def analyze_latest_crash():
    """Ищет последний краш-лог и возвращает понятную причину вылета."""
    crash_dir = os.path.join(GAME_DIR, "crash-reports")
    if not os.path.exists(crash_dir):
        return "Игра завершилась с ошибкой, но файл отчёта не создан. Попробуйте нажать «Починить клиент»."

    files = glob.glob(os.path.join(crash_dir, "*.txt"))
    if not files:
        return "Ошибка запуска Java. Проверьте выделенную память в настройках."

    latest_file = max(files, key=os.path.getmtime)
    try:
        with open(latest_file, "r", encoding="utf-8", errors="ignore") as f:
            content = f.read()

        if "OutOfMemoryError" in content:
            return "Недостаточно оперативной памяти (OutOfMemoryError)! Увеличьте ОЗУ в настройках."
        elif "UnsupportedClassVersionError" in content:
            return "Несовместимая версия Java. Нажмите «Починить клиент» для переустановки среды."
        elif "MixinApplyError" in content or "ModResolutionException" in content:
            return "Конфликт модов или шейдеров. Попробуйте очистить лишние дополнения."
        else:
            return f"Игра вылетела. Подробности сохранены в отчёте: {os.path.basename(latest_file)}"
    except Exception:
        return "Не удалось прочитать файл краш-лога."


# --- 3. КАТАЛОГ ШЕЙДЕРОВ (MODRINTH API) ---
def search_modrinth_shaders(query="", game_version=GAME_VERSION):
    """Search Modrinth's official API for shader projects."""
    url = "https://api.modrinth.com/v2/search"
    facets = f'[["project_type:shader"],["versions:{game_version}"]]'
    try:
        resp = requests.get(url, params={"query": query, "facets": facets, "limit": 8}, timeout=10)
        resp.raise_for_status()
        return resp.json().get("hits", [])
    except (requests.RequestException, ValueError):
        return []


def install_modrinth_shader(project_id, status_callback, game_dir=None, game_version=GAME_VERSION):
    """Download a compatible shader with checksum verification and atomic replacement."""
    import hashlib
    from pathlib import Path
    from urllib.parse import urlparse
    from uuid import uuid4

    temp_path = None
    try:
        resp = requests.get(f"https://api.modrinth.com/v2/project/{project_id}/version",
                            params={"game_versions": f'["{game_version}"]'}, timeout=15)
        resp.raise_for_status()
        versions = resp.json()
        if not isinstance(versions, list) or not versions:
            status_callback("Нет совместимой версии шейдера")
            return False
        files = versions[0].get("files", [])
        chosen = next((x for x in files if x.get("primary")), files[0] if files else None)
        if not chosen:
            status_callback("Нет файла для скачивания")
            return False
        filename = chosen["filename"]
        if Path(filename).name != filename or not filename.lower().endswith(".zip"):
            raise ValueError("Недопустимое имя файла шейдера")
        download_url = chosen["url"]
        parsed = urlparse(download_url)
        if parsed.scheme != "https" or parsed.hostname not in {"cdn.modrinth.com", "github.com", "objects.githubusercontent.com"}:
            raise ValueError("Недоверенный адрес загрузки")
        directory = (Path(game_dir).resolve() if game_dir else Path(GAME_DIR)) / "shaderpacks"
        directory.mkdir(parents=True, exist_ok=True)
        destination = directory / filename
        temp_path = directory / (filename + "." + uuid4().hex + ".part")
        status_callback(f"Скачивание {filename}...")
        digest = hashlib.sha512()
        total = 0
        with requests.get(download_url, stream=True, timeout=(10, 60), allow_redirects=False) as download:
            download.raise_for_status()
            if download.status_code != 200:
                raise ValueError("Неожиданный ответ сервера загрузки")
            with temp_path.open("wb") as out:
                for chunk in download.iter_content(chunk_size=65536):
                    if chunk:
                        total += len(chunk)
                        if total > 300 * 1024 * 1024:
                            raise ValueError("Шейдер превышает 300 МБ")
                        out.write(chunk)
                        digest.update(chunk)
        expected = chosen.get("hashes", {}).get("sha512")
        if not expected:
            raise ValueError("Нет SHA-512 для проверки загрузки")
        if digest.hexdigest().lower() != expected.lower():
            raise ValueError("Контрольная сумма шейдера не совпадает")
        temp_path.replace(destination)
        status_callback(f"Шейдер {filename} установлен!")
        return True
    except (requests.RequestException, ValueError, OSError, KeyError, TypeError) as exc:
        status_callback(f"Ошибка загрузки шейдера: {exc}")
        return False
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


# --- 4. ПРЕСЕТЫ ОПТИМИЗАЦИИ ---
def apply_graphics_preset(mode, game_dir=None):
    """Применяет пресет графики ('fps' или 'fancy') в файл options.txt."""
    options_path = os.path.join(game_dir or GAME_DIR, "options.txt")
    presets = {
        "fps": {
            "renderDistance": "6",
            "simulationDistance": "5",
            "graphicsMode": "0",
            "particles": "2",
            "enableVsync": "false",
            "entityShadows": "false"
        },
        "fancy": {
            "renderDistance": "14",
            "simulationDistance": "10",
            "graphicsMode": "1",
            "particles": "0",
            "enableVsync": "true",
            "entityShadows": "true"
        }
    }
    if mode not in presets:
        raise ValueError("Неизвестный пресет графики")
    target = presets[mode]
    lines = []
    if os.path.exists(options_path):
        with open(options_path, "r", encoding="utf-8") as f:
            lines = f.readlines()

    updated_keys = set()
    for i, line in enumerate(lines):
        if ":" in line:
            key, _old_value = line.split(":", 1)
            if key in target:
                lines[i] = f"{key}:{target[key]}\n"
                updated_keys.add(key)

    for k, v in target.items():
        if k not in updated_keys:
            lines.append(f"{k}:{v}\n")

    import tempfile
    os.makedirs(os.path.dirname(options_path), exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=os.path.dirname(options_path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.writelines(lines)
        os.replace(temp, options_path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def recommend_graphics_preset(total_ram_gb=None, logical_cpus=None, dedicated_gpu_bytes=None):
    """Recommend conservative graphics settings from hardware; does not change files."""
    import psutil

    try:
        ram = float(total_ram_gb if total_ram_gb is not None
                    else psutil.virtual_memory().total / (1024 ** 3))
        cpus = int(logical_cpus if logical_cpus is not None
                   else psutil.cpu_count(logical=True) or 1)
        gpu_gb = (float(dedicated_gpu_bytes) / (1024 ** 3)
                  if dedicated_gpu_bytes is not None else None)
    except (TypeError, ValueError, OverflowError):
        return "fps"

    if ram < 8 or cpus <= 4 or (gpu_gb is not None and gpu_gb < 2):
        return "fps"
    if ram >= 16 and cpus >= 8 and (gpu_gb is None or gpu_gb >= 4):
        return "fancy"
    return "fps"


# --- 5. ПЕРЕНОС НАСТРОЕК ИЗ ДРУГИХ ЛАУНЧЕРОВ ---
def import_from_default_minecraft():
    """Копирует options.txt и скриншоты из стандартной папки %APPDATA%/.minecraft."""
    default_mc = os.path.join(os.getenv("APPDATA") or os.path.expanduser("~"), ".minecraft")
    if not os.path.exists(default_mc):
        return False, "Стандартная папка .minecraft не найдена."

    copied_items = []
    src_options = os.path.join(default_mc, "options.txt")
    if os.path.exists(src_options):
        shutil.copy2(src_options, os.path.join(GAME_DIR, "options.txt"))
        copied_items.append("настройки управления и графики")

    src_screens = os.path.join(default_mc, "screenshots")
    dst_screens = os.path.join(GAME_DIR, "screenshots")
    if os.path.exists(src_screens):
        os.makedirs(dst_screens, exist_ok=True)
        for img in os.listdir(src_screens):
            s = os.path.join(src_screens, img)
            if os.path.isfile(s):
                shutil.copy2(s, os.path.join(dst_screens, img))
        copied_items.append("скриншоты")

    if not copied_items:
        return False, "В .minecraft не найдено файлов для переноса."
    return True, f"Успешно перенесено: {', '.join(copied_items)}!"
