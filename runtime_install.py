"""Automatic Mojang Java runtime management."""
import json
import re
from pathlib import Path
from java_runtime import java_major


def ensure_runtime(version, game_dir, required_major, callbacks, library):
    root = Path(game_dir).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)

    callbacks['setStatus'](
        'Проверка файлов Minecraft и требований Java...'
    )

    metadata_path = root / 'versions' / version / (version + '.json')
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

    metadata = json.loads(
        metadata_path.read_text(encoding='utf-8')
    )

    spec = metadata.get('javaVersion') or {
        'component': 'jre-legacy',
        'majorVersion': 8
    }

    component = spec.get('component')
    major = spec.get('majorVersion')

    if not isinstance(component, str) or not re.fullmatch(
        r'[a-zA-Z0-9_-]+', component
    ):
        raise RuntimeError('Некорректный компонент Java.')

    if type(major) is not int or major < 8:
        raise RuntimeError('Некорректная версия Java.')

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
