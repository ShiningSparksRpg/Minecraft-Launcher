# Release security checklist

The deployment pipeline is intentionally split between GitHub Actions and the VPS.

## Before publishing
- Windows CI compiles all Python modules and runs the complete test suite.
- The release job builds the Windows executable and versioned Inno Setup installer.
- The installer must pass silent install, executable hash comparison, and silent uninstall tests.
- The release ZIP contains exactly the launcher executable, versioned installer, metadata, and SHA-256 list.

## On the VPS
- The SFTP-only account can write only to its chrooted incoming directory.
- The watcher sees only final `release-*.zip` names; CI uploads to `.part` and renames only after transfer completion.
- The root service rejects unexpected paths, symlinks, extra files, invalid version/commit values, oversized files, and checksum mismatches.
- The service confirms the private key matches the public key and that the public key matches the launcher-embedded Ed25519 key.
- The signed manifest is verified locally before publication.
- Release files are placed in a new version directory; an existing version is never overwritten.
- The public manifest is replaced atomically only after the release files are in place.

## Recovery
- Rejected uploads are moved to `/var/lib/sparky-deploy/failed` with a sibling `.error` reason file.
- Successfully published uploads are moved to `/var/lib/sparky-deploy/processed`.
- A failed validation does not replace the currently published manifest.
- Never solve a signing-key mismatch by replacing the key automatically; investigate and reconcile the embedded public key first.
