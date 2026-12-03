# RC12 — подготовка публикации

1. Загрузите содержимое ZIP в собственный GitHub-репозиторий. Actions → Windows build → Run workflow. Артефакт содержит EXE, установщик и SHA256.txt. Windows-сборка пока не проверена.
2. На доверенном компьютере установите зависимости: `python -m pip install -r requirements.txt`.
3. Создайте ключ вне репозитория: `python tools/publish.py keygen ../publisher-private.pem`. Сохраните приватный ключ в защищённом месте; не отправляйте его в чат, GitHub или веб-каталог. Выведенный публичный ключ внесите в PUBLISHER_PUBLIC_KEY в config.py.
4. Выберите собственный HTTPS-хост. Укажите RELEASE_MANIFEST_URL, MODS_MANIFEST_URL и TRUSTED_DOWNLOAD_HOSTS в config.py. Пересоберите EXE после настройки.
5. Подпишите установщик: `python tools/publish.py release ../publisher-private.pem installer/ShiningSparksRPG-Setup-1.0.0-rc12.exe https://example.com/releases/ 1.0.0-rc12 release.json`.
6. Подпишите каталог разрешённых серверных модов: `python tools/publish.py mods ../publisher-private.pem server-mods https://example.com/mods/ 1.0.0-rc12 mods.json 1.21.11 fabric`. Замените example.com реальным хостом. Опубликуйте файлы и соответствующие JSON по настроенным URL. Не распространяйте моды без разрешения лицензии.
7. Проверьте Windows 10/11: чистая установка, Java, вход Microsoft с собственным Client ID, запуск Minecraft, подключение к серверу, обновление, конфликт модов, сохранение миров. Не публикуйте до проверки.

Подпись манифеста Ed25519 не является подписью Windows Authenticode. Ключ издателя и адреса не заданы; сетевые функции остаются отключёнными до настройки. 37 локальных тестов пройдены, включая проверку подписи и отклонение HTTP. Оригинальный EXE не изменён.
