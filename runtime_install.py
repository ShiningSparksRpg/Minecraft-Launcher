"""Install the Mojang-managed runtime selected by Minecraft version metadata."""
from pathlib import Path
import re
from java_runtime import java_major


def ensure_runtime(version, game_dir, required_major, callbacks, library):
    # Install vanilla metadata and assets using the existing launcher library.
    library.install.install_minecraft_version(version, game_dir, callback=callbacks)
    import json
    metadata = json.loads((Path(game_dir) / 'versions' / version / (version + '.json')).read_text(encoding='utf-8'))
    spec = metadata.get('javaVersion') or {'component': 'jre-legacy', 'majorVersion': 8}
    component = spec.get('component', '')
    if not isinstance(component, str) or not re.fullmatch(r'[a-zA-Z0-9_-]+', component):
        raise RuntimeError('Некорректный компонент Java в метаданных Minecraft.')
    if spec.get('majorVersion') != required_major:
        raise RuntimeError('Версия Java в метаданных Minecraft не совпадает с ожидаемой.')
    runtime = library.runtime
    def locate():
        path = runtime.get_executable_path(component, game_dir)
        if path and Path(path).is_file() and java_major(str(path)) == required_major:
            return str(path)
        return None
    path = locate()
    if not path:
        callbacks['setStatus'](f'Установка Java {required_major} из каталога Minecraft…')
        runtime.install_jvm_runtime(component, game_dir, callback=callbacks)
        path = locate()
    if not path:
        raise RuntimeError(f'Не удалось подготовить Java {required_major}. Проверьте интернет или укажите Java вручную.')
    return path, required_major
