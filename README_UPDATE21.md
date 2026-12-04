# Sparky Launcher — Update 21: public release verification

## Release distribution

- The VPS release publisher writes the current installer download page to `/var/www/shining-sparks-launcher/index.html`.
- The page is generated from the same validated release metadata as the signed update manifest.
- Publishing the exact same version and identical EXE/installer bytes is idempotent. A duplicate version containing different bytes is rejected.
- The release deployment workflow now performs a public end-to-end check after SFTP upload: landing page HTTP 200, manifest HTTP 200, Ed25519 signature, version, first-party HTTPS URL, installer byte count and SHA-256, and the download link on the page.
- The check does not trust a successful SFTP upload as proof that the release is publicly available.

## Auto-update safety

- The client checks the signed manifest in the background and never follows redirects.
- It accepts only the configured Sparky Monitoring HTTPS host.
- The installer download is streamed to a temporary file, bounded by the signed size and SHA-256, and atomically moved into place only after verification.
- The detached Windows helper waits for the current launcher process to exit, starts Inno Setup silently in the existing installation directory, and relaunches the launcher.
- User game data and profiles remain outside the application replacement.

## CI coverage

- Added tests for signed public manifest validation and exact installer bytes.
- Added tests for publishing the download page and retrying an identical release.
- The Windows QA job still gates EXE and installer creation on the full Python test suite, syntax checks, silent installation and uninstallation.

## Deployment prerequisite

The root-owned VPS watcher must be installed or refreshed using the one-time setup script in `deployment/install-vps.sh`. The GitHub workflow can upload to the isolated SFTP inbox, but cannot elevate the restricted SFTP account to root. The public verification step will fail rather than report success if the site page, manifest or installer is not actually served.
