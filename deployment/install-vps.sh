#!/usr/bin/env bash
set -euo pipefail

test "$(id -u)" -eq 0 || { echo "Run this installer as root"; exit 1; }
command -v curl >/dev/null
command -v openssl >/dev/null
command -v systemctl >/dev/null

ROOT="$(mktemp -d /tmp/sparky-launcher-setup.XXXXXX)"
trap 'rm -rf "$ROOT"' EXIT
BASE="https://raw.githubusercontent.com/ShiningSparksRpg/Minecraft-Launcher/a697fb4ee7c76da849fe9ffff4e83e22c9ab728a/deployment"
for file in deploy_release.py sparky-launcher-deploy.service sparky-launcher-deploy.path; do
    curl --fail --silent --show-error --location --retry 3 "$BASE/$file" -o "$ROOT/$file"
done

test -f /root/shining-sparks-keys/private.pem
test -f /root/shining-sparks-keys/public.pem
id sparky-deploy >/dev/null
test -d /var/lib/sparky-deploy/incoming
test -d /var/www/shining-sparks-launcher/releases
test -d /var/www/shining-sparks-launcher/manifests

install -o root -g root -m 0755 "$ROOT/deploy_release.py" /usr/local/sbin/sparky-launcher-deploy.py
install -o root -g root -m 0644 "$ROOT/sparky-launcher-deploy.service" /etc/systemd/system/sparky-launcher-deploy.service
install -o root -g root -m 0644 "$ROOT/sparky-launcher-deploy.path" /etc/systemd/system/sparky-launcher-deploy.path
install -d -o root -g root -m 0700 /var/lib/sparky-deploy/processed /var/lib/sparky-deploy/failed
chown sparky-deploy:sparky-deploy /var/lib/sparky-deploy/incoming
chmod 0700 /var/lib/sparky-deploy/incoming

/usr/bin/python3 -m py_compile /usr/local/sbin/sparky-launcher-deploy.py
/usr/bin/python3 - <<'PY'
import base64, subprocess
from pathlib import Path
expected = "BJR6MymQsJW3lfWuA2zVg/pyjYpxI60GInoE5WbzJHg="
private = Path("/root/shining-sparks-keys/private.pem")
public = Path("/root/shining-sparks-keys/public.pem")
a = subprocess.check_output(["openssl","pkey","-in",str(private),"-pubout","-outform","DER"])
b = subprocess.check_output(["openssl","pkey","-pubin","-in",str(public),"-outform","DER"])
assert a == b, "Private and public signing keys do not match"
assert base64.b64encode(b[-32:]).decode() == expected, "VPS key does not match launcher embedded key"
print("Publisher key pair verified against Sparky Launcher")
PY

systemctl daemon-reload
systemctl enable --now sparky-launcher-deploy.path
systemctl --no-pager --full status sparky-launcher-deploy.path
echo "Sparky Launcher release watcher installed. No release has been published by this script."

echo "Refreshing the public Sparky Launcher page from the already-published release..."
/usr/bin/python3 - "$ROOT/page-refresh.zip" <<'PY'
import base64, hashlib, json, re, subprocess, sys, zipfile
from pathlib import Path

webroot = Path("/var/www/shining-sparks-launcher")
manifest_path = webroot / "manifests/release.json"
envelope = json.loads(manifest_path.read_text(encoding="utf-8"))
payload = envelope["payload"]
version = payload["version"]
commit = payload["commit"]
if not re.fullmatch(r"\d+\.\d+\.\d+", version):
    raise SystemExit("Current public release version is invalid")
if not re.fullmatch(r"[0-9a-f]{40}", commit):
    raise SystemExit("Current public release commit is invalid")

# Verify the existing manifest signature before trusting its version or hashes.
signature = base64.b64decode(envelope["signature"], validate=True)
canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
payload_file = Path(sys.argv[1]).with_suffix(".payload")
signature_file = Path(sys.argv[1]).with_suffix(".signature")
payload_file.write_bytes(canonical)
signature_file.write_bytes(signature)
public_key = Path("/root/shining-sparks-keys/public.pem")
subprocess.run(
    ["openssl", "pkeyutl", "-verify", "-pubin", "-inkey", str(public_key),
     "-rawin", "-in", str(payload_file), "-sigfile", str(signature_file)],
    check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
)

installer_name = f"SparkyLauncher-Setup-{version}.exe"
release_dir = webroot / "releases" / version
files = {
    "SparkyLauncher.exe": release_dir / "SparkyLauncher.exe",
    installer_name: release_dir / installer_name,
}
data = {name: path.read_bytes() for name, path in files.items()}
installer = data[installer_name]
if hashlib.sha256(installer).hexdigest() != payload["sha256"]:
    raise SystemExit("Existing installer does not match signed manifest")
if len(installer) != payload["size"]:
    raise SystemExit("Existing installer size does not match signed manifest")
meta = json.dumps({"version": version, "commit": commit}, separators=(",", ":")).encode("utf-8")
sums = "".join(hashlib.sha256(blob).hexdigest() + "  " + name + "\n" for name, blob in data.items()).encode("ascii")
with zipfile.ZipFile(sys.argv[1], "w", compression=zipfile.ZIP_DEFLATED) as archive:
    archive.writestr("SparkyLauncher.exe", data["SparkyLauncher.exe"])
    archive.writestr(installer_name, data[installer_name])
    archive.writestr("release-meta.json", meta)
    archive.writestr("SHA256SUMS", sums)
print(f"Verified existing signed release {version}; prepared a page-only refresh")
PY

backup_dir="/var/backups/sparky-launcher"
install -d -o root -g root -m 0700 "$backup_dir"
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
cp -a /var/www/shining-sparks-launcher/index.html "$backup_dir/index.html.$stamp"
cp -a /var/www/shining-sparks-launcher/manifests/release.json "$backup_dir/release.json.$stamp"
/usr/bin/python3 - "$ROOT/deploy_release.py" "$ROOT/page-refresh.zip" <<'PY'
import importlib.util, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location("sparky_launcher_deploy", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.process(Path(sys.argv[2]))
PY

WEBROOT="/var/www/shining-sparks-launcher"
grep -Fq 'Выберите платформу' "$WEBROOT/index.html"
grep -Fq 'Windows 10 / 11' "$WEBROOT/index.html"
grep -Fq 'macOS' "$WEBROOT/index.html"
grep -Fq 'Linux' "$WEBROOT/index.html"
grep -Fq 'Android' "$WEBROOT/index.html"
grep -Fq 'Скоро' "$WEBROOT/index.html"
if grep -Eq 'Ed25519|SHA-256|Ice Side News 2' "$WEBROOT/index.html"; then
    echo "Technical-only content remains visible; refusing to report success"
    exit 1
fi
echo "Public Sparky Launcher page refreshed successfully."
