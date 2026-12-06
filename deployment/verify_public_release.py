#!/usr/bin/env python3
"""Verify the public Sparky Launcher page, signed manifest and installer bytes."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

BASE = "https://sparky-monitoring.ru/launcher/"
MANIFEST_URL = BASE + "manifests/release.json"
EXPECTED_HOST = "sparky-monitoring.ru"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise RuntimeError(f"Unexpected HTTP redirect ({code}) to {newurl}")


def fetch(url: str, timeout: int = 20) -> bytes:
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != EXPECTED_HOST or parsed.username or parsed.password:
        raise RuntimeError("Refusing non-first-party HTTPS URL")
    request = Request(url, headers={"User-Agent": "SparkyLauncher-PublicReleaseCheck"})
    with build_opener(NoRedirect).open(request, timeout=timeout) as response:
        if response.status != 200:
            raise RuntimeError(f"Unexpected HTTP status {response.status}: {url}")
        return response.read()


def verify_signature(payload: dict, signature_b64: str, public_key_b64: str) -> None:
    raw_key = base64.b64decode(public_key_b64, validate=True)
    signature = base64.b64decode(signature_b64, validate=True)
    if len(raw_key) != 32 or len(signature) != 64:
        raise RuntimeError("Invalid Ed25519 key or signature length")
    der = bytes.fromhex("302a300506032b6570032100") + raw_key
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    with tempfile.TemporaryDirectory(prefix="sparky-public-check-") as tmp:
        root = Path(tmp)
        der_path, payload_path, signature_path = root / "public.der", root / "payload.json", root / "signature.bin"
        der_path.write_bytes(der)
        payload_path.write_bytes(canonical)
        signature_path.write_bytes(signature)
        pem_path = root / "public.pem"
        subprocess.run(["openssl", "pkey", "-pubin", "-inform", "DER", "-in", str(der_path), "-out", str(pem_path)],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        subprocess.run(["openssl", "pkeyutl", "-verify", "-pubin", "-inkey", str(pem_path), "-rawin",
                        "-in", str(payload_path), "-sigfile", str(signature_path)],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def verify_once(expected_version: str, public_key_b64: str) -> dict:
    page = fetch(BASE)
    if b"Sparky Launcher" not in page:
        raise RuntimeError("Public launcher page does not contain the Sparky Launcher brand")
    envelope = json.loads(fetch(MANIFEST_URL).decode("utf-8"))
    payload = envelope["payload"]
    verify_signature(payload, envelope["signature"], public_key_b64)
    if payload.get("version") != expected_version:
        raise RuntimeError(f"Manifest version is {payload.get('version')!r}; expected {expected_version}")
    url = payload.get("url", "")
    parsed = urlparse(url)
    expected_path = f"/launcher/releases/{expected_version}/SparkyLauncher-Setup-{expected_version}.exe"
    if parsed.scheme != "https" or parsed.hostname != EXPECTED_HOST or parsed.path != expected_path:
        raise RuntimeError("Manifest installer URL is not the expected first-party versioned URL")
    installer = fetch(url, timeout=90)
    if len(installer) != payload.get("size"):
        raise RuntimeError("Public installer size does not match signed manifest")
    digest = hashlib.sha256(installer).hexdigest()
    if digest != str(payload.get("sha256", "")).lower():
        raise RuntimeError("Public installer SHA-256 does not match signed manifest")
    if url.encode("ascii") not in page and expected_path.encode("ascii") not in page:
        raise RuntimeError("Public launcher page does not link to the current installer")
    return {"version": expected_version, "installer_bytes": len(installer), "sha256": digest,
            "page": BASE, "manifest": MANIFEST_URL, "installer": url}


def verify_baseline(request: dict, public_key_b64: str) -> dict:
    baseline = request["baseline"]
    result = verify_once(baseline["version"], public_key_b64)
    if result["sha256"] != baseline["installer_sha256"]:
        raise RuntimeError("Signed baseline installer SHA-256 differs from release request")
    version = request["version"]
    target = BASE + f"releases/{version}/SparkyLauncher-Setup-{version}.exe"
    try:
        fetch(target)
    except HTTPError as exc:
        if exc.code != 404:
            raise
    else:
        raise RuntimeError("Candidate installer already exists at its public release URL")
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", required=True)
    parser.add_argument("--public-key", required=True)
    parser.add_argument("--attempts", type=int, default=12)
    parser.add_argument("--delay", type=int, default=5)
    args = parser.parse_args()
    last_error = None
    for attempt in range(max(1, args.attempts)):
        try:
            print(json.dumps(verify_once(args.version, args.public_key), ensure_ascii=False, indent=2))
            return 0
        except (HTTPError, URLError, TimeoutError, RuntimeError, KeyError, ValueError, json.JSONDecodeError) as exc:
            last_error = exc
            if attempt + 1 < args.attempts:
                time.sleep(max(1, args.delay))
    raise SystemExit(f"Public release verification failed after {args.attempts} attempts: {last_error}")


if __name__ == "__main__":
    raise SystemExit(main())
