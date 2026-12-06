#!/usr/bin/env python3
"""Root-only, fail-closed activation of launcher releases uploaded over SFTP."""
from __future__ import annotations
import argparse
import base64, hashlib, html, json, os, re, shutil, subprocess, tempfile, zipfile
from datetime import datetime, timezone
from pathlib import Path

INCOMING=Path("/var/lib/sparky-deploy/incoming")
PROCESSED=Path("/var/lib/sparky-deploy/processed")
FAILED=Path("/var/lib/sparky-deploy/failed")
WEBROOT=Path("/var/www/shining-sparks-launcher")
RELEASES=WEBROOT/"releases"
MANIFESTS=WEBROOT/"manifests"
PRIVATE_KEY=Path("/root/shining-sparks-keys/private.pem")
PUBLIC_KEY=Path("/root/shining-sparks-keys/public.pem")
EXPECTED_PUBLIC_KEY_B64="BJR6MymQsJW3lfWuA2zVg/pyjYpxI60GInoE5WbzJHg="
MAX_ARCHIVE=180*1024*1024
MAX_FILE=150*1024*1024
VERSION_RE=re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")
COMMIT_RE=re.compile(r"^[0-9a-f]{40}$")
FIXED={"SparkyLauncher.exe","release-meta.json","SHA256SUMS"}

def run(*args):
    return subprocess.run(args,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE).stdout

def verify_publisher_keys():
    if not PRIVATE_KEY.is_file() or not PUBLIC_KEY.is_file():
        raise RuntimeError("Publisher signing keys are missing")
    private_der=run("openssl","pkey","-in",str(PRIVATE_KEY),"-pubout","-outform","DER")
    public_der=run("openssl","pkey","-pubin","-in",str(PUBLIC_KEY),"-outform","DER")
    if private_der!=public_der or len(public_der)<32:
        raise RuntimeError("Publisher private/public keys do not match")
    if base64.b64encode(public_der[-32:]).decode("ascii")!=EXPECTED_PUBLIC_KEY_B64:
        raise RuntimeError("VPS signing key does not match the public key embedded in Sparky Launcher")

def parse_sums(text,expected):
    result={}
    for line in text.splitlines():
        m=re.fullmatch(r"([0-9a-fA-F]{64})  ([A-Za-z0-9_.-]+)",line)
        if not m or m.group(2) in result:
            raise ValueError("Invalid SHA256SUMS")
        result[m.group(2)]=m.group(1).lower()
    if set(result)!=expected:
        raise ValueError("SHA256SUMS file list does not match release contents")
    return result

def safe_extract(archive_path,staging):
    if archive_path.is_symlink() or not archive_path.is_file():
        raise ValueError("Release upload must be a regular, non-symlink file")
    if archive_path.stat().st_size>MAX_ARCHIVE:
        raise ValueError("Release archive is too large")
    with zipfile.ZipFile(archive_path) as archive:
        infos=archive.infolist()
        names=[i.filename for i in infos]
        if len(names)!=4 or len(names)!=len(set(names)):
            raise ValueError("Unexpected release archive contents")
        for i in infos:
            mode=(i.external_attr>>16)&0xFFFF
            if (i.is_dir() or i.filename.startswith(("/","\\")) or ".." in Path(i.filename).parts
                or "\\" in i.filename or (mode and (mode&0o170000)==0o120000)
                or i.file_size>MAX_FILE or i.file_size<1):
                raise ValueError("Unsafe release archive entry")
        meta=json.loads(archive.read("release-meta.json").decode("utf-8"))
        if not isinstance(meta,dict):
            raise ValueError("Invalid release metadata")
        version,commit=meta.get("version"),meta.get("commit")
        if not isinstance(version,str) or not VERSION_RE.fullmatch(version):
            raise ValueError("Invalid release version")
        if not isinstance(commit,str) or not COMMIT_RE.fullmatch(commit):
            raise ValueError("Invalid source commit")
        installer=f"SparkyLauncher-Setup-{version}.exe"
        if set(names)!=(FIXED|{installer}):
            raise ValueError("Release files do not match version metadata")
        sums=parse_sums(archive.read("SHA256SUMS").decode("ascii"),{"SparkyLauncher.exe",installer})
        extracted={}
        for name in ("SparkyLauncher.exe",installer):
            data=archive.read(name)
            if hashlib.sha256(data).hexdigest()!=sums[name]:
                raise ValueError(f"SHA-256 mismatch: {name}")
            target=staging/name
            target.write_bytes(data)
            extracted[name]=target
        return meta,extracted

def canonical(payload):
    return json.dumps(payload,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode("utf-8")

def sign_manifest(payload,staging):
    payload_file=staging/"payload.json"
    signature_file=staging/"signature.bin"
    payload_file.write_bytes(canonical(payload))
    run("openssl","pkeyutl","-sign","-inkey",str(PRIVATE_KEY),"-rawin","-in",str(payload_file),"-out",str(signature_file))
    run("openssl","pkeyutl","-verify","-pubin","-inkey",str(PUBLIC_KEY),"-rawin","-in",str(payload_file),"-sigfile",str(signature_file))
    envelope={"payload":payload,"signature":base64.b64encode(signature_file.read_bytes()).decode("ascii")}
    return (json.dumps(envelope,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode("utf-8")

def render_page(version, url):
    installer_url=html.escape(url,quote=True)
    return f"""<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#eaf7ff">
<meta name="description" content="Sparky Launcher — удобный запуск Minecraft. Скачать для Windows.">
<title>Sparky Launcher</title>
<style>
:root{{--ink:#19384e;--muted:#607d91;--blue:#69bfe9;--line:#d8edf8;--ice:#f1f9fe}}
*{{box-sizing:border-box}}
body{{margin:0;min-height:100vh;background:linear-gradient(145deg,#eaf7ff,#f8fcff 58%,#e4f4ff);color:var(--ink);font:16px/1.5 "Segoe UI",Arial,sans-serif;padding:24px;display:grid;place-items:center}}
main{{width:min(720px,100%);background:#fff;border:1px solid var(--line);border-radius:28px;padding:clamp(22px,5vw,44px);box-shadow:0 24px 70px #8bbbd333}}
.brand{{display:flex;align-items:center;justify-content:center;gap:14px;margin-bottom:8px}}
.mark{{width:54px;height:54px;border-radius:17px;background:linear-gradient(145deg,#9cddf7,#4da8d7);display:grid;place-items:center;color:#fff;font-size:30px;font-weight:900;box-shadow:0 8px 20px #69bfe944}}
h1{{font-size:clamp(30px,7vw,46px);line-height:1.1;margin:0}}
.lead{{text-align:center;color:var(--muted);margin:8px 0 24px}}
.version{{display:table;margin:0 auto 26px;background:#e8f6ff;border-radius:999px;padding:6px 15px;font-weight:700;color:#247ba8}}
h2{{font-size:19px;text-align:center;margin:0 0 14px}}
.platforms{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}}
.platform{{border:1px solid var(--line);border-radius:18px;padding:18px;background:var(--ice);text-align:left;min-width:0}}
.platform h3{{margin:0 0 4px;font-size:18px}}.platform p{{margin:0;color:var(--muted);font-size:14px}}
a.download{{display:block;margin-top:14px;padding:12px 14px;background:var(--blue);color:#10344b;text-decoration:none;text-align:center;font-weight:800;border-radius:12px}}
.soon{{display:block;margin-top:14px;padding:12px 14px;background:#e7edf1;color:#718391;text-align:center;font-weight:700;border-radius:12px}}
a:focus-visible{{outline:3px solid #247ba8;outline-offset:4px}}
footer{{margin-top:28px;text-align:center;font-size:14px;color:var(--muted)}}footer a{{color:#318fbe}}
@media(max-width:520px){{body{{padding:12px}}main{{border-radius:22px}}.platforms{{grid-template-columns:1fr}}}}
</style></head>
<body><main>
<div class="brand"><div class="mark" aria-hidden="true">S</div><h1>Sparky Launcher</h1></div>
<p class="lead">Твой Minecraft. Твои приключения.</p>
<span class="version">Актуальная версия · v. {html.escape(version)}</span>
<h2>Выберите платформу</h2>
<section class="platforms" aria-label="Платформы">
<div class="platform"><h3>Windows</h3><p>Windows 10 / 11 · 64-бит</p><a class="download" href="{installer_url}" download>Скачать</a></div>
<div class="platform"><h3>macOS</h3><p>Intel и Apple Silicon</p><span class="soon">Скоро</span></div>
<div class="platform"><h3>Linux</h3><p>64-бит</p><span class="soon">Скоро</span></div>
<div class="platform"><h3>Android</h3><p>Мобильная версия</p><span class="soon">Скоро</span></div>
</section>
<footer>© Sparky Launcher · <a href="https://sparky-monitoring.ru/">Sparky Monitoring</a></footer>
</main></body></html>
""".encode("utf-8")

def sync_directory(path):
    if os.name == "posix":
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def write_durable(path, data):
    with path.open("xb") as stream:
        stream.write(data)
        stream.flush()
        path.chmod(0o644)
        os.fsync(stream.fileno())


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def installer_url(version):
    return f"https://sparky-monitoring.ru/launcher/releases/{version}/SparkyLauncher-Setup-{version}.exe"


def verify_snapshot_content(manifest, page):
    envelope = json.loads(manifest)
    payload = envelope["payload"]
    version = payload["version"]
    if not VERSION_RE.fullmatch(version) or not COMMIT_RE.fullmatch(payload["commit"]):
        raise ValueError("Invalid signed release identity")
    url = installer_url(version)
    if payload["url"] != url:
        raise ValueError("Invalid signed installer URL")
    url_path = url.removeprefix("https://sparky-monitoring.ru")
    if url.encode("ascii") not in page and url_path.encode("ascii") not in page:
        raise ValueError("Page does not link to the signed installer")
    signature = base64.b64decode(envelope["signature"], validate=True)
    if len(signature) != 64:
        raise ValueError("Invalid Ed25519 signature length")
    with tempfile.TemporaryDirectory(prefix="sparky-verify-") as temp:
        signed, sig = Path(temp) / "payload.json", Path(temp) / "signature.bin"
        signed.write_bytes(canonical(payload))
        sig.write_bytes(signature)
        run("openssl", "pkeyutl", "-verify", "-pubin", "-inkey", str(PUBLIC_KEY),
            "-rawin", "-in", str(signed), "-sigfile", str(sig))

    release = RELEASES / version
    installer = release / f"SparkyLauncher-Setup-{version}.exe"
    launcher = release / "SparkyLauncher.exe"
    if release.is_symlink() or any(file.is_symlink() or not file.is_file() for file in (installer, launcher)):
        raise ValueError("Signed release files are missing or unsafe")
    if installer.stat().st_size != payload["size"] or digest(installer) != payload["sha256"]:
        raise ValueError("Installer does not match signed manifest")
    return payload, digest(launcher)


def snapshot_id(version, manifest, page):
    return f"{version}-{hashlib.sha256(hashlib.sha256(manifest).digest() + page).hexdigest()}"


def save_snapshot(manifest, page, version, launcher_hash):
    root = WEBROOT / ".release-snapshots"
    root.mkdir(mode=0o755, exist_ok=True)
    sync_directory(WEBROOT)
    name = snapshot_id(version, manifest, page)
    target = root / name
    components = {"release.json": manifest, "index.html": page, "launcher.sha256": launcher_hash.encode("ascii")}
    if target.is_symlink():
        raise ValueError("Invalid release snapshot directory")
    if target.exists():
        for filename, data in components.items():
            existing = target / filename
            if existing.is_symlink() or not existing.is_file() or existing.read_bytes() != data:
                raise ValueError("Existing release snapshot differs")
        return name

    with tempfile.TemporaryDirectory(prefix=".staging-", dir=root) as temp:
        staging = Path(temp)
        for filename, data in components.items():
            write_durable(staging / filename, data)
        staging.chmod(0o755)
        sync_directory(staging)
        os.rename(staging, target)
    sync_directory(root)
    return name


def valid_snapshot_name(name):
    return re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+-[0-9a-f]{64}", name)


def verified_snapshot(name):
    if not valid_snapshot_name(name):
        raise ValueError("Invalid release snapshot name")
    directory = WEBROOT / ".release-snapshots" / name
    files = [directory / filename for filename in ("release.json", "index.html", "launcher.sha256")]
    if directory.is_symlink() or any(file.is_symlink() or not file.is_file() for file in files):
        raise ValueError("Release snapshot is missing or unsafe")
    manifest, page, launcher_hash = (file.read_bytes() for file in files)
    payload, actual_launcher = verify_snapshot_content(manifest, page)
    if name != snapshot_id(payload["version"], manifest, page) or launcher_hash != actual_launcher.encode("ascii"):
        raise ValueError("Release snapshot contents differ from the preserved files")
    return payload, manifest


def replace_link(path, target):
    if path.is_symlink() and os.readlink(path) == target:
        sync_directory(path.parent)
        return
    with tempfile.TemporaryDirectory(prefix=".release-link-", dir=path.parent) as temp:
        link = Path(temp) / "link"
        link.symlink_to(target, target_is_directory=path.name == ".active-release")
        sync_directory(link.parent)
        os.replace(link, path)
        sync_directory(path.parent)


def read_active_snapshot():
    pointer = WEBROOT / ".active-release"
    if pointer.is_symlink():
        target = Path(os.readlink(pointer))
        if target.parent != Path(".release-snapshots"):
            raise ValueError("Unexpected active release pointer")
        if not valid_snapshot_name(target.name):
            raise ValueError("Invalid active release snapshot name")
        return target.name
    if pointer.exists():
        raise ValueError("Unexpected active release pointer type")
    return None


def public_links():
    return {
        WEBROOT / "index.html": ".active-release/index.html",
        MANIFESTS / "release.json": "../.active-release/release.json",
    }


def ensure_public_links(active):
    for path, target in public_links().items():
        if path.is_symlink():
            if os.readlink(path) != target:
                raise ValueError(f"Unexpected public release link: {path.name}")
        elif path.exists():
            if active is None or not path.is_file():
                raise ValueError(f"Unexpected public release path: {path.name}")
            stored = WEBROOT / ".release-snapshots" / active / path.name
            if path.read_bytes() != stored.read_bytes():
                raise ValueError(f"Public release differs from active snapshot: {path.name}")
        replace_link(path, target)


def prepare_public_paths():
    active = read_active_snapshot()
    payload, manifest = None, None
    if active is not None:
        payload, manifest = verified_snapshot(active)
    else:
        page_path = WEBROOT / "index.html"
        manifest_path = MANIFESTS / "release.json"
        if page_path.is_file() or manifest_path.is_file():
            if any(path.is_symlink() or not path.is_file() for path in (page_path, manifest_path)):
                raise ValueError("Incomplete legacy release")
            manifest, page = manifest_path.read_bytes(), page_path.read_bytes()
            payload, launcher_hash = verify_snapshot_content(manifest, page)
            active = save_snapshot(manifest, page, payload["version"], launcher_hash)
            replace_link(WEBROOT / ".active-release", f".release-snapshots/{active}")

    # Legacy public files are replaced individually with byte-identical links.
    # A retry can complete that conversion without changing the active version.
    ensure_public_links(active)
    return payload, manifest


def version_tuple(version):
    return tuple(map(int, version.split(".")))


def store_release_files(files, version):
    final_dir = RELEASES / version
    already_published = final_dir.exists()
    if final_dir.is_symlink():
        raise ValueError("Invalid release directory")
    if already_published:
        for name, source in files.items():
            existing = final_dir / name
            if existing.is_symlink() or not existing.is_file() or digest(existing) != digest(source):
                raise FileExistsError(f"Release {version} already exists with different bytes; refusing to overwrite")
            with existing.open("rb") as stream:
                os.fsync(stream.fileno())
        sync_directory(final_dir)
    else:
        with tempfile.TemporaryDirectory(prefix=f".{version}-", dir=RELEASES) as temp:
            staging = Path(temp)
            for name, source in files.items():
                target = staging / name
                with source.open("rb") as incoming, target.open("xb") as output:
                    shutil.copyfileobj(incoming, output)
                    output.flush()
                    target.chmod(0o644)
                    os.fsync(output.fileno())
            staging.chmod(0o755)
            sync_directory(staging)
            os.rename(staging, final_dir)
    sync_directory(RELEASES)


def process(archive_path):
    verify_publisher_keys()
    PROCESSED.mkdir(mode=0o700, parents=True, exist_ok=True)
    FAILED.mkdir(mode=0o700, parents=True, exist_ok=True)
    RELEASES.mkdir(mode=0o755, parents=True, exist_ok=True)
    MANIFESTS.mkdir(mode=0o755, parents=True, exist_ok=True)
    sync_directory(WEBROOT)

    with tempfile.TemporaryDirectory(prefix="sparky-release-") as temp:
        staging = Path(temp)
        meta, files = safe_extract(archive_path, staging)
        version = meta["version"]
        installer = files[f"SparkyLauncher-Setup-{version}.exe"]
        installer_hash = digest(installer)
        active_payload, manifest = prepare_public_paths()
        if active_payload and version_tuple(version) < version_tuple(active_payload["version"]):
            raise ValueError("Ordinary publication cannot downgrade the active release")
        if active_payload and version == active_payload["version"]:
            if (active_payload["commit"] != meta["commit"] or active_payload["sha256"] != installer_hash
                or active_payload["size"] != installer.stat().st_size):
                raise ValueError("Active release metadata does not match retry")
        else:
            payload = {
                "version": version, "url": installer_url(version), "sha256": installer_hash,
                "size": installer.stat().st_size, "commit": meta["commit"],
                "published_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            }
            manifest = sign_manifest(payload, staging)
        store_release_files(files, version)
        page = render_page(version, installer_url(version))
        name = save_snapshot(manifest, page, version, digest(files["SparkyLauncher.exe"]))
        replace_link(WEBROOT / ".active-release", f".release-snapshots/{name}")
        return name


def restore_snapshot(name, *, expected_active):
    """Restore a named snapshot after verifying it and matching the expected active pointer."""
    verify_publisher_keys()
    active = read_active_snapshot()
    if active is None or active != expected_active:
        raise ValueError("Active release changed; refusing recovery")
    verified_snapshot(name)
    ensure_public_links(active)
    replace_link(WEBROOT / ".active-release", f".release-snapshots/{name}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    operation = parser.add_mutually_exclusive_group()
    operation.add_argument("--active-snapshot", action="store_true", help="print the active snapshot ID")
    operation.add_argument("--restore", metavar="SNAPSHOT", help="restore a verified snapshot under the deployment lock")
    parser.add_argument("--expected-active", metavar="SNAPSHOT")
    args = parser.parse_args(argv)
    if bool(args.restore) != bool(args.expected_active):
        parser.error("--restore and --expected-active must be supplied together")
    if args.active_snapshot:
        active = read_active_snapshot()
        if active is None:
            parser.exit(1, "No active release snapshot\n")
        print(active)
        return 0
    if args.restore:
        restore_snapshot(args.restore, expected_active=args.expected_active)
        print(f"Restored {args.restore}")
        return 0

    INCOMING.mkdir(mode=0o700,parents=True,exist_ok=True)
    for archive in sorted(INCOMING.glob("release-*.zip"),key=lambda p:p.stat().st_mtime):
        try:
            process(archive)
            shutil.move(str(archive),str(PROCESSED/archive.name))
            print(f"Published {archive.name}")
        except Exception as exc:
            FAILED.mkdir(mode=0o700,parents=True,exist_ok=True)
            (FAILED/(archive.name+".error")).write_text(f"{type(exc).__name__}: {exc}\n",encoding="utf-8")
            shutil.move(str(archive),str(FAILED/archive.name))
            print(f"Rejected {archive.name}: {type(exc).__name__}: {exc}")
    return 0

if __name__=="__main__":
    raise SystemExit(main())
