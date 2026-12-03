# SPARKY LAUNCHER — Update 12

## Безопасность учётных данных и игровых профилей

- Добавлен `secure_store.py`: в Windows учётные данные хранятся через Windows Credential Manager (пакет `keyring`).
- Токены не записываются в `launcher_config.json`; при чтении старой конфигурации выполняется миграция, после чего очищенная конфигурация сразу сохраняется.
- Если Credential Manager недоступен, токен не сохраняется в открытом виде. Локальный/offline запуск остаётся доступным; это не Microsoft OAuth.
- Усилена проверка ZIP-импорта профилей: повторные имена, шифрование, symlink, подозрительная компрессия, чрезмерный размер и traversal отклоняются.
- Добавлена `verify_profile(profile_id)` для проверки структуры `versions`, `libraries`, `assets` без изменения файлов.
- Добавлены unit-тесты жизненного цикла профиля и защиты ZIP.

## Установка и проверки на Windows

```powershell
py -m pip install -r requirements.txt
py -m compileall .
py -m unittest discover -s tests -v
```

## Ограничения

Это не Microsoft OAuth и не подтверждение владения Minecraft. Для официального входа отдельно реализуются Microsoft OAuth, Xbox Live/XSTS и Minecraft Services. Реальный тест Windows 10/11 и запуск игры требуется выполнить на целевой машине.
