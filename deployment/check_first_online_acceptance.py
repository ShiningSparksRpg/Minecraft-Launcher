#!/usr/bin/env python3
"""Prove the first online release came through the active native branch rules."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from automatic_release_gate import check_candidate, has_main_rules, verify_archive

REQUEST=Path("deployment/requests/online-release.json")
PIN={"version":"1.0.26","commit":"5b9b37487bc61ba1a78f3da0e3668387379c2ace",
     "digest":"32fe5015da8ce891debf842e8a420a513bdaa6e8c6622cd6e5d1b2c3d83b40f9",
     "run_id":47772154075,"artifact_id":16039365514}

def require(condition,message):
    if not condition: raise ValueError(message)

def no_bypass(rule):
    if "bypass_actors" in rule:
        return rule["bypass_actors"]==[]
    # GitHub can omit the actor list for a read-only token. This exact
    # ruleset revision was independently read with visibility of an empty list.
    stamp=rule.get("updated_at")
    if not isinstance(stamp,str):return False
    try:
        actual=datetime.fromisoformat(stamp.replace("Z","+00:00")).astimezone(timezone.utc)
    except ValueError:
        return False
    return actual==datetime(2026,12,7,11,1,7,768000,tzinfo=timezone.utc)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence",type=Path)
    parser.add_argument("commit")
    parser.add_argument("--artifact",action="store_true")
    args=parser.parse_args()
    require(bool(re.fullmatch(r"[a-f0-9]{40}",args.commit)),"Invalid checked-out main commit")
    get=lambda name:json.loads((args.evidence/name).read_text())
    rule=get("ruleset.json")
    branch=get("branch.json")
    require(rule.get("id")==28927657 and rule.get("enforcement")=="active"
            and rule.get("target")=="branch","Expected active native Launcher ruleset")
    require(no_bypass(rule),"Ruleset bypass list not empty or its verified revision changed")
    require(rule.get("conditions",{}).get("ref_name")=={"exclude":[],"include":["~DEFAULT_BRANCH"]},
            "Unexpected native branch targets")
    require(branch.get("commit",{}).get("sha")==args.commit,"Protected main moved during preparation")
    require(has_main_rules(branch,rule.get("rules",[])),"Native main required checks are missing or changed")
    required=[item for r in rule["rules"] if r.get("type")=="required_status_checks"
              for item in (r.get("parameters") or {}).get("required_status_checks",[])]
    require({"context":"launcher-release-checks","integration_id":15368} in required,"Required check must come from GitHub Actions")
    files=get("files.json")
    pr=get("pr.json")
    head=pr["head"]["sha"]
    require(pr.get("merged") is True and pr.get("merge_commit_sha")==args.commit
            and pr["base"]["ref"]=="main" and pr["head"]["repo"]["full_name"]=="ShiningSparksRpg/Minecraft-Launcher"
            and len(files)==1 and files[0].get("filename")==REQUEST.as_posix()
            and files[0].get("status") in {"added","modified"},"Expected a merged PR containing only the pinned first release request")
    checks=[row for row in get("checks.json")["check_runs"] if row.get("name")=="launcher-release-checks"
            and row.get("head_sha")==head and row.get("app",{}).get("id")==15368]
    require(len(checks)==1 and checks[0].get("status")=="completed" and checks[0].get("conclusion")=="success",
            "No exact successful GitHub Actions check for the release PR")
    linked=checks[0].get("pull_requests") or []
    require(not linked or any(ref.get("number")==pr.get("number") for ref in linked),
            "The check points to a different PR")
    # GitHub can clear the PR links of a check after a squash merge. Validate
    # the exact source workflow and the actual release verification step.
    ci=get("approval-run.json")
    jobs=get("approval-jobs.json")["jobs"]
    pattern=r"https://github\.com/ShiningSparksRpg/Minecraft-Launcher/actions/runs/([0-9]+)/job/([0-9]+)"
    url=re.fullmatch(pattern,checks[0].get("details_url",""))
    require(url is not None and ci.get("id")==int(url[1]) and ci.get("workflow_id")==444013950
            and ci.get("event")=="pull_request" and ci.get("head_sha")==head
            and (ci.get("head_repository") or {}).get("full_name")=="ShiningSparksRpg/Minecraft-Launcher"
            and ci.get("status")=="completed" and ci.get("conclusion")=="success",
            "Release pull request did not pass the expected source workflow")
    validated=[j for j in jobs if j.get("id")==int(url[2]) and j.get("id")==checks[0].get("id")
               and j.get("name")=="launcher-release-checks" and j.get("conclusion")=="success"]
    require(len(validated)==1 and any(step.get("name")=="Validate release request and the exact installed Windows QA build"
                                     and step.get("conclusion")=="success" for step in validated[0].get("steps",[])),
            "The exact candidate validation step did not run successfully")
    require(REQUEST.stat().st_size<=4096 and json.loads(REQUEST.read_text())==PIN,"Only the exact first .online release is in scope")
    if args.artifact:
        digest=check_candidate(PIN,get("run.json"),get("artifact.json"),get("jobs.json")["jobs"])
        verify_archive(args.evidence/"candidate.zip",digest)
    print("Protected first online staging request verified")

if __name__=="__main__":
    main()
