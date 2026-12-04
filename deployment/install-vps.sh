#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "\${BASH_SOURCE[0]}")" && pwd)"
test "$(id -u)" -eq 0 || { echo "Run as root"; exit 1; }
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
echo "Sparky Launcher release watcher installed. No release has been published."
