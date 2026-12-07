#!/usr/bin/env python3
"""Root-only, fail-closed activation of launcher releases uploaded over SFTP."""
from __future__ import annotations
import base64, hashlib, html, json, os, re, shutil, stat, subprocess, tempfile, zipfile
from datetime import datetime, timezone
from pathlib import Path

INCOMING=Path("/var/lib/sparky-deploy/incoming")
PROCESSED=Path("/var/lib/sparky-deploy/processed")
FAILED=Path("/var/lib/sparky-deploy/failed")
WEBROOT=Path("/var/www/shining-sparks-launcher")
RELEASES=WEBROOT/"releases"
MANIFESTS=WEBROOT/"manifests"
PROJECT_WEBROOT=WEBROOT/"project-online"
LEGACY_ORIGIN="https://sparky-monitoring.ru"
PROJECT_ORIGIN="https://sparky-project.online"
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

def process(archive_path, *, stage_project=False, publish_legacy=True):
    if not stage_project and not publish_legacy:
        raise ValueError("No publisher output selected")
    verify_publisher_keys()
    PROCESSED.mkdir(mode=0o700,parents=True,exist_ok=True)
    FAILED.mkdir(mode=0o700,parents=True,exist_ok=True)
    RELEASES.mkdir(mode=0o755,parents=True,exist_ok=True)
    if publish_legacy:
        MANIFESTS.mkdir(mode=0o755,parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="sparky-release-") as temp:
        staging=Path(temp)
        meta,files=safe_extract(archive_path,staging)
        version=meta["version"]
        final_dir=RELEASES/version
        installer=f"SparkyLauncher-Setup-{version}.exe"
        digest=hashlib.sha256(files[installer].read_bytes()).hexdigest()
        already_published = final_dir.exists()
        if already_published:
            existing_installer = final_dir/installer
            existing_launcher = final_dir/"SparkyLauncher.exe"
            if (not existing_installer.is_file() or not existing_launcher.is_file()
                or hashlib.sha256(existing_installer.read_bytes()).hexdigest()!=digest
                or hashlib.sha256(existing_launcher.read_bytes()).hexdigest()!=hashlib.sha256(files["SparkyLauncher.exe"].read_bytes()).hexdigest()):
                raise FileExistsError(f"Release {version} already exists with different bytes; refusing to overwrite")
        payload={"version":version,
                 "url":f"{LEGACY_ORIGIN}/launcher/releases/{version}/{installer}",
                 "sha256":digest,"size":files[installer].stat().st_size,
                 "commit":meta["commit"],
                 "published_at":datetime.now(timezone.utc).isoformat(timespec="seconds")}
        manifest=sign_manifest(payload,staging) if publish_legacy else None
        project_manifest=None
        if stage_project:
            _prepare_project_output()
            _check_project_version(version)
            project_payload=dict(payload,url=f"{PROJECT_ORIGIN}/launcher/releases/{version}/{installer}")
            project_manifest=sign_manifest(project_payload,staging)
        if not already_published:
            release_tmp=Path(tempfile.mkdtemp(prefix=f".{version}-",dir=RELEASES))
            try:
                for name,source in files.items():
                    shutil.copyfile(source,release_tmp/name)
                for path in release_tmp.iterdir():
                    os.chmod(path,0o644)
                # Nginx must be able to traverse the published version directory.
                os.chmod(release_tmp,0o755)
                os.replace(release_tmp,final_dir)
            finally:
                if release_tmp.exists():
                    shutil.rmtree(release_tmp,ignore_errors=True)
        if manifest is not None:
            _write_public(MANIFESTS/"release.json",manifest)
            _write_public(WEBROOT/"index.html",render_download_page(version,payload["url"],LEGACY_ORIGIN))
        if project_manifest is not None:
            _write_public(PROJECT_WEBROOT/"index.html",
                          render_download_page(version,project_payload["url"],PROJECT_ORIGIN))
            _write_public(PROJECT_WEBROOT/"manifests"/"release.json",project_manifest)


def _prepare_project_output():
    # Keep the new public files within the existing systemd write allowance.
    # This directory must never contain private material.
    if PROJECT_WEBROOT != WEBROOT/"project-online":
        raise RuntimeError("Unexpected project publisher directory")
    for path in (WEBROOT, PROJECT_WEBROOT, PROJECT_WEBROOT/"manifests"):
        path.mkdir(mode=0o755,exist_ok=True)
        status=path.lstat()
        if not stat.S_ISDIR(status.st_mode) or status.st_uid!=os.geteuid() or status.st_mode & 0o022:
            raise RuntimeError("Unsafe project publisher directory")
        if path!=WEBROOT:
            # The deployed service runs with UMask=0077; Nginx needs traverse.
            path.chmod(0o755)


def _check_project_version(version):
    manifest=PROJECT_WEBROOT/"manifests"/"release.json"
    try:
        status=manifest.lstat()
    except FileNotFoundError:
        return
    if not stat.S_ISREG(status.st_mode) or status.st_uid!=os.geteuid() or status.st_mode & 0o022 or status.st_size>65536:
        raise RuntimeError("Unsafe existing .online manifest")
    previous=json.loads(manifest.read_text(encoding="utf-8"))["payload"]["version"]
    if not isinstance(previous,str) or VERSION_RE.fullmatch(previous) is None:
        raise RuntimeError("Invalid existing .online release version")
    if tuple(map(int,version.split(".")))<tuple(map(int,previous.split("."))):
        raise ValueError("Refusing to downgrade the .online Launcher")


def _write_public(path, data):
    path.parent.mkdir(mode=0o755,parents=True,exist_ok=True)
    fd,tmp_name=tempfile.mkstemp(prefix="publish-",suffix=".tmp",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(tmp_name,0o644)
        os.replace(tmp_name,path)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)


def render_download_page(version,installer_url,origin):
    installer_url=html.escape(installer_url,quote=True)
    page=f"""<!doctype html>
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
<footer>© Sparky Launcher · <a href="{origin}/">Sparky Monitoring</a></footer>
</main></body></html>
"""
    return page.encode("utf-8")


def main():
    mode=os.environ.get("SPARKY_STAGE_PROJECT_RELEASE","0")
    if mode not in {"0","1","only"}:
        raise SystemExit("Invalid SPARKY_STAGE_PROJECT_RELEASE")
    INCOMING.mkdir(mode=0o700,parents=True,exist_ok=True)
    archives=[*INCOMING.glob("release-*.zip"),*INCOMING.glob("project-release-*.zip")]
    for archive in sorted(archives,key=lambda p:p.stat().st_mtime):
        try:
            if archive.name.startswith("project-release-")!=(mode=="only"):
                raise ValueError("Release archive prefix does not match publisher mode")
            process(archive,stage_project=mode in {"1","only"},publish_legacy=mode!="only")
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
