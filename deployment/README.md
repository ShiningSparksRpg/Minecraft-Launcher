# Sparky Launcher release deployment

## Launcher content

- The home page shows the live top-server ranking from the existing public HTTPS endpoint `https://sparky-monitoring.ru/api/public/servers`.
- Ranking order is supplied by Sparky Monitoring and must not be re-sorted by the launcher.
- Telegram news integration is intentionally removed; the home-page space is used for the server ranking.
- Server logos are fetched only from the first-party `sparky-monitoring.ru` upload path.
- The launcher does not send Minecraft or Microsoft credentials to Sparky Monitoring.

## Release flow

1. Windows release CI runs syntax checks, the full test suite, a Windows build, and installer install/uninstall smoke tests.
2. A version tag (`v*`) or an explicit workflow dispatch starts `.github/workflows/release-deploy.yml`.
3. CI creates a ZIP containing the launcher EXE, versioned installer, metadata and SHA-256 checksums.
4. CI uploads the ZIP and the one-time VPS setup bundle over the restricted SFTP-only `sparky-deploy` account.
5. The root-owned systemd path watcher validates the archive, verifies the VPS Ed25519 key pair against the public key embedded in the launcher, creates and verifies a signed release manifest, then atomically publishes the versioned files and `/launcher/manifests/release.json`.

## One-time VPS setup

Run this one-time command in the VPS root shell:

```bash
curl -fsSL https://raw.githubusercontent.com/ShiningSparksRpg/Minecraft-Launcher/smart-server-connect/deployment/install-vps.sh | bash
```

The installer fetches its companion files over HTTPS, checks the publisher key pair against the public key embedded in the launcher, and only then enables the watcher. It does not publish a release by itself; any queued release is processed only after all checks pass.

The deployment service fails closed. It refuses unexpected archive entries, invalid versions or commit IDs, checksum mismatches, signing-key mismatches, invalid signatures, and attempts to overwrite an existing version. Failed uploads are moved to `/var/lib/sparky-deploy/failed`; successfully published archives are moved to `/var/lib/sparky-deploy/processed`.

## Security boundaries

- Never upload or commit `private.pem`, SSH private keys, passwords, or GitHub secrets.
- The deployment SSH account is restricted to SFTP and chrooted to its incoming directory.
- The VPS signing key remains on the VPS and is never exposed to GitHub Actions.
- The updater must verify the Ed25519 signature, HTTPS host, file size and SHA-256 before offering a package. Installation remains an explicit user action.
