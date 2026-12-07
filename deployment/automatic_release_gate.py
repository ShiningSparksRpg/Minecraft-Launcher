#!/usr/bin/env python3
"""Read-only preflight for a normal .online Launcher release; never publishes."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

from verify_public_release import verify_signature

REPO = "ShiningSparksRpg/Minecraft-Launcher"
HOST = "sparky-project.online"
QA_WORKFLOW = 443812793
QA_KEY = "BJR6MymQsJW3lfWuA2zVg/pyjYpxI60GInoE5WbzJHg="
PR_CHECK = "launcher-release-checks"
HEX = re.compile(r"[a-f0-9]{64}\Z")
COMMIT = re.compile(r"[a-f0-9]{40}\Z")
VERSION = re.compile(r"(?:0|[1-9]\d{0,5})(?:\.(?:0|[1-9]\d{0,5})){2}\Z")
MAX_ARCHIVE = 180 * 1024 * 1024

def version(v):
    if not isinstance(v, str) or not VERSION.fullmatch(v):
        raise ValueError("Invalid version")
    return tuple(map(int,v.split(".")))

def check_candidate(request, run, artifact, jobs):
    ver = request.get("version")
    version(ver)
    sha, digest = request.get("commit"), request.get("digest")
    run_id, artifact_id = request.get("run_id"), request.get("artifact_id")
    if (not isinstance(sha,str) or not COMMIT.fullmatch(sha) or not isinstance(digest,str) or not HEX.fullmatch(digest)
        or type(run_id) is not int or run_id < 1 or type(artifact_id) is not int or artifact_id < 1):
        raise ValueError("Unpinned input")
    if (run.get("id") != run_id or run.get("head_sha") != sha or run.get("workflow_id") != QA_WORKFLOW
        or run.get("status") != "completed" or run.get("conclusion") != "success"
        or run.get("event") != "push" or run.get("head_branch") != f"qa/launcher-{ver}-domain-transition"
        or (run.get("head_repository") or {}).get("full_name") != REPO):
        raise ValueError("Unexpected QA run or provenance")
    windows=[j for j in jobs if j.get("name")=="windows-no-publish"]
    if len(windows)!=1 or windows[0].get("status")!="completed" or windows[0].get("conclusion")!="success":
        raise ValueError("Windows QA is missing or unsuccessful")
    installs=[s for s in windows[0].get("steps",[]) if s.get("name")=="Install and verify the exact candidate"]
    if len(installs)!=1 or installs[0].get("status")!="completed" or installs[0].get("conclusion")!="success":
        raise ValueError("Installed candidate was not verified")
    provenance=artifact.get("workflow_run") or {}
    size=artifact.get("size_in_bytes")
    if (artifact.get("id")!=artifact_id or artifact.get("expired") is not False
        or artifact.get("name")!=f"SparkyLauncher-{ver}-domain-QA"
        or artifact.get("digest")!="sha256:"+digest
        or provenance.get("id")!=run_id or provenance.get("head_sha")!=sha
        or type(size) is not int or not 1<=size<=MAX_ARCHIVE):
        raise ValueError("Unexpected, expired, or oversized QA artifact")
    return digest

def verify_archive(path,digest):
    if not 1<=path.stat().st_size<=MAX_ARCHIVE:
        raise ValueError("Archived bytes exceed the limit")
    with path.open("rb") as stream:
        if hashlib.file_digest(stream,"sha256").hexdigest()!=digest:
            raise ValueError("Archive SHA-256 does not match the pin")

def has_main_rules(branch, rules):
    if branch.get("name") != "main" or branch.get("protected") is not True:
        return False
    types={r.get("type") for r in rules}
    required=[item.get("context") for r in rules if r.get("type")=="required_status_checks"
              for item in (r.get("parameters") or {}).get("required_status_checks",[])]
    return {"pull_request","non_fast_forward"}.issubset(types) and PR_CHECK in required

def current_online_version(status,path,key=QA_KEY):
    if status!=200:
        raise ValueError("The live .online manifest does not return HTTP 200 without redirects")
    if not 1<=path.stat().st_size<=128*1024:
        raise ValueError("Unexpected manifest size")
    raw=path.read_bytes()
    envelope=json.loads(raw)
    payload=envelope["payload"]
    verify_signature(payload,envelope["signature"],key)
    ver=payload.get("version")
    numeric=version(ver)
    if payload.get("url")!=f"https://{HOST}/launcher/releases/{ver}/SparkyLauncher-Setup-{ver}.exe":
        raise ValueError("Live manifest does not point directly to .online")
    return numeric

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence",required=True,type=Path)
    args=parser.parse_args()
    base=args.evidence
    def read(name):return json.loads((base/name).read_text(encoding="utf-8"))
    request=read("request.json")
    blockers=[]
    candidate=False
    try:
        digest=check_candidate(request,read("run.json"),read("artifact.json"),read("jobs.json")["jobs"])
        verify_archive(base/"candidate.zip",digest)
        candidate=True
    except (OSError,ValueError,TypeError,KeyError) as error:
        blockers.append(str(error))
    try:
        if not has_main_rules(read("branch.json"),read("rules.json")):
            blockers.append("main must require PR, block non-fast-forward pushes and require launcher-release-checks")
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        blockers.append("main protections could not be verified")
    try:
        current=current_online_version(int((base/"live-status.txt").read_text()),base/"live-manifest.json")
        if version(request["version"])<=current:
            blockers.append("The candidate must be newer than the live signed release")
    except (OSError,ValueError,TypeError,KeyError,RuntimeError) as error:
        blockers.append(str(error))
    except Exception:
        blockers.append("The live publisher signature or manifest could not be verified")
    print(json.dumps({"mode":"read-only","candidate_verified":candidate,"gate_ready":not blockers,"blockers":blockers},ensure_ascii=False,indent=2))
    return 0 if not blockers else 1

if __name__=="__main__":
    sys.exit(main())
