# Sparky Launcher v. 1.0.3 — automatic updates and website distribution

## What changed

- The launcher checks the publisher-signed release manifest in the background shortly after startup.
- A manual **Проверить обновления** action is available in the left sidebar.
- Updates are accepted only from `https://sparky-monitoring.ru/launcher/manifests/release.json`.
- Ed25519 signature, trusted HTTPS host, declared file size and SHA-256 are verified before the installer is started.
- The verified installer updates the existing installation directory silently. The running launcher exits first, the installer replaces the application, and the launcher is started again.
- The user does not need to download or run the setup file for every future version.
- Existing profiles, worlds, mods, settings and Microsoft account data stay in their user-data folders and are not part of the application replacement.

## Website distribution

- Public page: https://sparky-monitoring.ru/launcher/
- Versioned installers: `/launcher/releases/<version>/SparkyLauncher-Setup-<version>.exe`
- Signed update manifest: `/launcher/manifests/release.json`
- The VPS release watcher validates each uploaded bundle, verifies the publisher key, publishes the versioned installer and atomically replaces the signed manifest.
- The website download page and in-app updater use the same published release.

## First update

Sparky Launcher v. 1.0.2 does not contain the integrated in-app update check. Users already on 1.0.2 must install v. 1.0.3 once from the website. After that bootstrap update, future versions are delivered by the built-in updater without manually reinstalling.

## Safety and recovery

- A bad signature, wrong host, redirect, size mismatch or SHA-256 mismatch blocks the update.
- The installer keeps a rollback copy of the previous executable until the new executable is in place.
- If the installer fails, the hand-off helper attempts to start the existing launcher again.
- The update helper never overwrites user game data or Minecraft profiles.

## Validation

The Windows QA workflow must pass syntax checks, the complete automated test suite, EXE build, installer build, silent installation and uninstallation checks before the release is published.
