"""Offline publisher CLI. Keep private keys outside the repository."""
import argparse, base64, hashlib, json, os, sys
from pathlib import Path
from urllib.parse import urlparse, quote
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from update_manager import _canonical_payload, verify_release_manifest, MAX_MANIFEST_BYTES
from release_services import version_key

def sign_file(key, path, url, version, **extra):
    version_key(version)
    with path.open('rb') as f:
        digest = hashlib.file_digest(f, 'sha256').hexdigest()
    payload = dict(version=version, url=url, sha256=digest, size=path.stat().st_size, **extra)
    envelope = dict(payload=payload, signature=base64.b64encode(key.sign(_canonical_payload(payload))).decode())
    verify_release_manifest(json.dumps(envelope).encode(), public(key), {urlparse(url).hostname})
    return envelope

def public(key):
    return base64.b64encode(key.public_key().public_bytes_raw()).decode()

def main():
    p=argparse.ArgumentParser(); sub=p.add_subparsers(dest='cmd', required=True)
    g=sub.add_parser('keygen'); g.add_argument('key', type=Path)
    for name in ('release','mods'):
        s=sub.add_parser(name); s.add_argument('key',type=Path); s.add_argument('source',type=Path); s.add_argument('base_url'); s.add_argument('version'); s.add_argument('output',type=Path)
        if name=='mods':
            s.add_argument('minecraft_version'); s.add_argument('loader')
    a=p.parse_args()
    if a.cmd=='keygen':
        key=Ed25519PrivateKey.generate()
        fd=os.open(a.key,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'wb') as f: f.write(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
        print(public(key)); return
    key=serialization.load_pem_private_key(a.key.read_bytes(),password=None)
    base=a.base_url.rstrip('/')+'/'
    parsed=urlparse(base)
    if parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment: p.error('HTTPS base URL required')
    if a.cmd=='release':
        if a.source.suffix.lower()!='.exe': p.error('Expected EXE installer')
        result=sign_file(key,a.source,base+quote(a.source.name),a.version)
    else:
        import re
        files=sorted(a.source.glob('*.jar'))
        if not files or len(files)>200 or len({f.name.lower() for f in files})!=len(files): p.error('Expected 1–200 unique JAR files')
        if any(not re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9_.-]{0,150}\.jar',f.name) for f in files): p.error('Invalid mod filename')
        result=[sign_file(key,f,base+quote(f.name),a.version,filename=f.name,minecraft_version=a.minecraft_version,loader=a.loader) for f in files]
    raw=json.dumps(result,ensure_ascii=False,indent=2).encode()
    if len(raw)>MAX_MANIFEST_BYTES: p.error('Manifest too large')
    with a.output.open('xb') as f: f.write(raw)

if __name__=='__main__': main()
