"""Explicit CI integration with an actual JDK, no Minecraft account or network."""
import json
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import game_engine
from java_runtime import java_major
from runtime_install import ensure_runtime


def test_real_java_runtime_and_game_engine(tmp_path):
    java = Path(os.environ["JAVA_HOME"]) / "bin" / ("java.exe" if os.name == "nt" else "java")
    assert java.is_file()
    assert java_major(str(java)) == 21
    metadata = tmp_path / "versions" / "1.21.11" / "1.21.11.json"
    metadata.parent.mkdir(parents=True)
    metadata.write_text(json.dumps({"javaVersion": {
        "component": "java-runtime-test", "majorVersion": 21
    }}), encoding="utf-8")
    cb = {key: Mock() for key in ("setStatus", "setProgress", "setMax")}
    lib = Mock()
    lib.runtime.get_executable_path.return_value = str(java)
    assert ensure_runtime("1.21.11", str(tmp_path), 21, cb, lib) == (str(java.resolve()), 21)
    lib.install.install_minecraft_version.assert_not_called()
    lib.runtime.install_jvm_runtime.assert_not_called()

    # Real JVM executes source-file mode; only Minecraft-specific network,
    # account and command construction are replaced by test fixtures.
    source = tmp_path / "SparkyProbe.java"
    source.write_text(
        'class SparkyProbe { public static void main(String[] args) { '
        'System.out.println("SPARKY_JAVA_ENGINE_OK"); '
        'if (args.length > 0) { System.err.println("UnsupportedClassVersionError"); System.exit(7); } } }',
        encoding="utf-8")
    for failure in (False, True):
        finish = Mock()
        command = [str(java), "-Xmx256M", str(source)] + (["fail"] if failure else [])
        with patch.object(game_engine, "GAME_DIR", str(tmp_path)), \
             patch.object(game_engine, "_resolve_profile", return_value=("1.21.11", "vanilla", str(tmp_path), 2, str(java))), \
             patch.object(game_engine, "_installed_version_id", return_value="1.21.11"), \
             patch("psutil.virtual_memory", return_value=SimpleNamespace(available=8*1024**3, total=16*1024**3)), \
             patch("microsoft_auth.get_valid_minecraft_credentials", return_value={}), \
             patch.object(game_engine.mclib.command, "get_minecraft_command", return_value=command):
            game_engine.run_minecraft({"active_nick": "Player"}, cb, finish)
        finish.assert_called_once()
        log = (tmp_path / "logs" / "sparky-launcher-latest.log").read_text(encoding="utf-8")
        assert "SPARKY_JAVA_ENGINE_OK" in log
        if failure:
            assert "Exit code: 7" in log
            assert "Diagnosis: java:" in log
            assert "кодом 7" in cb["setStatus"].call_args.args[0]
        else:
            assert cb["setStatus"].call_args.args[0] == "Готов к запуску"
