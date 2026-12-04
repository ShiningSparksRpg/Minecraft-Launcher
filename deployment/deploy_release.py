#!/usr/bin/env python3
"""Root-only, fail-closed activation of launcher releases uploaded over SFTP."""
from __future__ import annotations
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

def process(archive_path):
    verify_publisher_keys()
    PROCESSED.mkdir(mode=0o700,parents=True,exist_ok=True)
    FAILED.mkdir(mode=0o700,parents=True,exist_ok=True)
    RELEASES.mkdir(mode=0o755,parents=True,exist_ok=True)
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
                 "url":f"https://sparky-monitoring.ru/launcher/releases/{version}/{installer}",
                 "sha256":digest,"size":files[installer].stat().st_size,
                 "commit":meta["commit"],
                 "published_at":datetime.now(timezone.utc).isoformat(timespec="seconds")}
        manifest=sign_manifest(payload,staging)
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
        fd,tmp_name=tempfile.mkstemp(prefix="release-",suffix=".json",dir=MANIFESTS)
        try:
            with os.fdopen(fd,"wb") as stream:
                stream.write(manifest); stream.flush(); os.fsync(stream.fileno())
            os.chmod(tmp_name,0o644)
            os.replace(tmp_name,MANIFESTS/"release.json")
        finally:
            if os.path.exists(tmp_name): os.unlink(tmp_name)

        installer_url=html.escape(payload["url"],quote=True)
        page=f"""<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#eaf7ff">
<meta name="description" content="Скачайте Sparky Launcher для Minecraft. Установка один раз, дальнейшие обновления автоматически.">
<title>Sparky Launcher — скачать</title>
<style>
:root{{--bg:#eaf7ff;--blue:#69bfe9;--ink:#19384e;--muted:#607d91;--white:#fff}}
*{{box-sizing:border-box}}body{{margin:0;min-height:100vh;background:linear-gradient(145deg,#eaf7ff,#f8fcff 58%,#e4f4ff);color:var(--ink);font:16px/1.6 "Segoe UI",Arial,sans-serif;display:grid;place-items:center;padding:24px}}
main{{width:min(760px,100%);background:var(--white);border:1px solid #d5ecfa;border-radius:28px;padding:clamp(28px,6vw,56px);box-shadow:0 24px 70px #8bbbd333}}
.kicker{{color:#318fbe;font-weight:700;letter-spacing:.12em;text-transform:uppercase;font-size:12px}}h1{{font-size:clamp(36px,7vw,56px);line-height:1.08;margin:12px 0}}p{{color:var(--muted)}}.version{{display:inline-block;background:#e8f6ff;border-radius:999px;padding:6px 14px;font-weight:700;color:#247ba8}}
a.download{{display:inline-flex;align-items:center;justify-content:center;margin:24px 0 12px;padding:15px 25px;background:var(--blue);color:#10344b;text-decoration:none;font-weight:800;border-radius:14px;box-shadow:0 8px 20px #69bfe944}}a.download:hover{{background:#91d3f3}}
.features{{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin-top:24px}}.feature{{background:#f4faff;border:1px solid #e0f0fa;border-radius:14px;padding:14px}}.feature strong{{display:block}}small{{color:var(--muted)}}footer{{margin-top:32px;font-size:13px;color:var(--muted)}}footer a{{color:#318fbe}}
</style></head>
<body><main><div class="kicker">Sparky Launcher</div><h1>Твой Minecraft.<br>Твои приключения.</h1>
<p>Установи лаунчер один раз. Новые версии будут загружаться и устанавливаться прямо из приложения — без повторного ручного скачивания установщика.</p>
<span class="version">Актуальная версия v. {html.escape(version)}</span><br>
<a class="download" href="{installer_url}" download>Скачать установщик для Windows x64</a>
<div><small>Windows 10 / 11 · EXE · SHA-256 проверяется лаунчером перед обновлением</small></div>
<div class="features"><div class="feature"><strong>Автообновления</strong><small>Проверка новых версий внутри лаунчера</small></div><div class="feature"><strong>Светло-голубой дизайн</strong><small>Утверждённый интерфейс Ice Side News 2</small></div><div class="feature"><strong>Безопасная доставка</strong><small>Подпись издателя Ed25519 и SHA-256</small></div></div>
<footer>© Sparky Launcher · <a href="https://sparky-monitoring.ru/">Sparky Monitoring</a></footer></main></body></html>
"""
        page_fd,page_tmp=tempfile.mkstemp(prefix="index-",suffix=".html",dir=WEBROOT)
        try:
            with os.fdopen(page_fd,"w",encoding="utf-8") as stream:
                stream.write(page)
                stream.flush()
                os.fsync(stream.fileno())
            os.chmod(page_tmp,0o644)
            os.replace(page_tmp,WEBROOT/"index.html")
        finally:
            if os.path.exists(page_tmp): os.unlink(page_tmp)

def main():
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
