"""Automatic Mojang Java runtime management."""
import json
import re
from pathlib import Path
from java_runtime import java_major


def metadata_path_for(version, game_dir):
    if not isinstance(version, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}", version):
        raise ValueError("Некорректный идентификатор Minecraft.")
    return Path(game_dir).expanduser().resolve() / "versions" / version / (version + ".json")


def read_java_spec(version, game_dir):
    """Read installed Mojang metadata without network requests."""
    path = metadata_path_for(version, game_dir)
    if not path.is_file():
        return None
    if path.stat().st_size > 4 * 1024**2:
        raise RuntimeError("Метаданные Minecraft слишком велики.")
    metadata = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(metadata, dict):
        raise RuntimeError("Некорректные метаданные Minecraft.")
    spec = metadata.get("javaVersion")
    if spec is None:
        return None
    if not isinstance(spec, dict):
        raise RuntimeError("Некорректные требования Java.")
    component, major = spec.get("component"), spec.get("majorVersion")
    if not isinstance(component, str) or not re.fullmatch(r"[a-zA-Z0-9_-]+", component):
        raise RuntimeError("Некорректный компонент Java.")
    if type(major) is not int or major < 8:
        raise RuntimeError("Некорректная версия Java.")
    return component, major


def ensure_runtime(version, game_dir, required_major, callbacks, library):
    metadata_path = metadata_path_for(version, game_dir)
    root = Path(game_dir).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)

    callbacks['setStatus'](
        'Проверка файлов Minecraft и требований Java...'
    )

    # Metadata from an existing installation is enough to locate its Java.
    # Avoid a network-dependent full Minecraft install on every launch.
    if not metadata_path.is_file():
        library.install.install_minecraft_version(
            version, str(root), callback=callbacks
        )

    if not metadata_path.is_file():
        raise RuntimeError(
            'Не найдены метаданные установленной версии Minecraft.'
        )

    spec = read_java_spec(version, root)
    component, major = spec or ("jre-legacy", 8)

    if required_major is not None and major != required_major:
        raise RuntimeError(
            'Версия Java в метаданных Minecraft '
            'не совпадает с ожидаемой.'
        )

    runtime = library.runtime

    def locate():
        path = runtime.get_executable_path(
            component, str(root)
        )

        if not path:
            return None

        executable = Path(path).expanduser().resolve()

        if not executable.is_file():
            return None

        if java_major(str(executable)) != major:
            return None

        return str(executable)

    path = locate()

    if not path:
        callbacks['setStatus'](
            f'Автоматическое скачивание Java {major}...'
        )

        runtime.install_jvm_runtime(
            component, str(root), callback=callbacks
        )

        path = locate()

    if not path:
        raise RuntimeError(
            f'Не удалось подготовить Java {major}. '
            'Проверьте интернет и доступное место на диске.'
        )

    callbacks['setStatus'](
        f'Java {major} установлена и готова.'
    )

    return path, major
