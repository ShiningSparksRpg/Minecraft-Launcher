"""Download the immutable currently published baseline for a disposable QA job."""
import os
from pathlib import Path

from config import PUBLISHER_PUBLIC_KEY, RELEASE_MANIFEST_URL, TRUSTED_DOWNLOAD_HOSTS
from deployment.verify_public_release import fetch
from update_manager import download_verified_package, verify_release_manifest

BASELINE = "1.0.23"
BASELINE_DIGEST = "66903eeb3de33478a5ebca720508140ddaca495baf073d22e3da11e2b02fa413"


def main() -> None:
    raw = fetch(RELEASE_MANIFEST_URL)
    payload = verify_release_manifest(raw, PUBLISHER_PUBLIC_KEY, TRUSTED_DOWNLOAD_HOSTS)
    if payload["version"] != BASELINE or payload["sha256"].lower() != BASELINE_DIGEST:
        raise RuntimeError("The live signed manifest is not the expected public 1.0.23 baseline")
    expected = f"https://sparky-monitoring.ru/launcher/releases/{BASELINE}/SparkyLauncher-Setup-{BASELINE}.exe"
    if payload["url"] != expected:
        raise RuntimeError("Unexpected baseline installer URL")
    download_verified_package(payload, Path(os.environ["SPARKY_QA_BASELINE"]), TRUSTED_DOWNLOAD_HOSTS)
    print(f"Verified published {BASELINE} installer")


if __name__ == "__main__":
    main()
