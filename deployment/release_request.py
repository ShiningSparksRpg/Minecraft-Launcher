"""Validate a reviewed release request and prepare a bundle without deployment access."""

import argparse
import hashlib
import json
import re
import subprocess
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path, PurePosixPath

from deployment.deploy_release import MAX_ARCHIVE, MAX_FILE, safe_extract

REQUEST_FIELDS = {
    "schema", "repository", "repository_id", "version", "baseline",
    "exe_sha256", "installer_sha256", "windows_qa", "upgrade_qa",
}
REPOSITORY = ("ShiningSparksRpg/Minecraft-Launcher", 1481942466)
WINDOWS_POLICY = (
    442960336, ".github/workflows/sparky-ui-qa.yml",
    {"fabric-build", "launcher-tests", "Windows client build and install QA"},
)
HISTORICAL_UPGRADE_POLICY = (
    443058279, ".github/workflows/qa-final-1.0.24-upgrade.yml",
    {"verify-candidate", "upgrade"},
)
HISTORICAL_UPGRADE_RUN = (47660127950, "1529c39b90e6a1026d502f15be5adfb0fc438646")
UPGRADE_WORKFLOW = ".github/workflows/check-launcher-upgrade.yml"
QA_FIELDS = {
    "run_id", "run_attempt", "workflow_id", "workflow_path", "branch", "commit",
    "required_jobs", "artifact_id", "artifact_name", "archive_sha256",
}
VERSION_PATTERN = r"(?:0|[1-9][0-9]{0,5})(?:\.(?:0|[1-9][0-9]{0,5})){2}"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def strict_json(data):
    def unique_keys(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, f"Duplicate JSON key: {key}")
            result[key] = value
        return result

    return json.loads(data, object_pairs_hook=unique_keys)


def has_fields(value, fields):
    return isinstance(value, dict) and value.keys() == fields


def matches(value, pattern):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def positive_int(value):
    return type(value) is int and value > 0


def load_request(path, *, candidate_only=False):
    require(path.stat().st_size <= 32_768, "Release request is too large")
    request = strict_json(path.read_bytes())
    require(has_fields(request, REQUEST_FIELDS), "Unexpected release request fields")
    require(type(request["schema"]) is int and request["schema"] == 1, "Unsupported release request schema")
    require(matches(request["repository"], r"[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+"), "Invalid repository")
    require((request["repository"], request["repository_id"]) == REPOSITORY, "Untrusted repository")
    version = request["version"]
    baseline = request["baseline"]
    require(matches(version, VERSION_PATTERN), "Invalid release version")
    require(path.name == f"promote-{version}.json", "Request filename must match release version")
    require(has_fields(baseline, {"version", "exe_sha256", "installer_sha256"}), "Unexpected baseline fields")
    require(matches(baseline["version"], VERSION_PATTERN), "Invalid baseline version")
    require(
        tuple(map(int, version.split("."))) > tuple(map(int, baseline["version"].split("."))),
        "Candidate version must be newer than baseline",
    )
    for section in (request, baseline):
        for key in ("exe_sha256", "installer_sha256"):
            require(matches(section[key], r"[0-9a-f]{64}"), f"Invalid {key}")

    windows, upgrade = request["windows_qa"], request["upgrade_qa"]
    phases = [windows]
    if not candidate_only or upgrade is not None:
        phases.append(upgrade)
    for qa in phases:
        require(has_fields(qa, QA_FIELDS), "Unexpected QA selector fields")
        for key in ("run_id", "run_attempt", "artifact_id", "workflow_id"):
            require(positive_int(qa[key]), f"Invalid {key}")
        require(matches(qa["workflow_path"], r"\.github/workflows/[A-Za-z0-9_.-]+\.ya?ml"), "Invalid workflow path")
        require(matches(qa["branch"], r"[A-Za-z0-9_./-]+"), "Invalid source branch")
        require(matches(qa["artifact_name"], r"[A-Za-z0-9_.-]+"), "Invalid artifact name")
        require(matches(qa["commit"], r"[0-9a-f]{40}"), "Invalid commit")
        require(matches(qa["archive_sha256"], r"[0-9a-f]{64}"), "Invalid archive SHA-256")
        jobs = qa["required_jobs"]
        require(
            isinstance(jobs, list) and jobs and all(isinstance(job, str) and job.strip() for job in jobs),
            "Required QA jobs must be a nonempty list of names",
        )
        require(len(jobs) == len(set(jobs)), "Required QA job names must be distinct")
    require(qa_policy(windows) == WINDOWS_POLICY, "Untrusted Windows QA policy")
    if upgrade is None:
        return request
    if qa_policy(upgrade) == HISTORICAL_UPGRADE_POLICY:
        require(
            version == "1.0.24" and (upgrade["run_id"], upgrade["commit"]) == HISTORICAL_UPGRADE_RUN,
            "Untrusted historical upgrade run",
        )
    else:
        require(
            upgrade["workflow_path"] == UPGRADE_WORKFLOW and upgrade["branch"] == "main"
            and set(upgrade["required_jobs"]) == {"verify-candidate", "upgrade"}
            and upgrade["artifact_name"] == f"SparkyLauncher-{version}-Isolated-Upgrade-QA",
            "Untrusted upgrade QA policy",
        )

    for key in ("run_id", "workflow_id", "artifact_id"):
        require(request["windows_qa"][key] != request["upgrade_qa"][key], f"QA phases must have different {key}")
    return request


def qa_policy(qa):
    return qa["workflow_id"], qa["workflow_path"], set(qa["required_jobs"])


def verify_github(request, qa, github_json):
    repository = request["repository"]
    repo_id = request["repository_id"]
    prefix = f"repos/{repository}/actions"
    generic_upgrade = qa["workflow_path"] == UPGRADE_WORKFLOW
    if generic_upgrade:
        workflow = github_json(f"{prefix}/workflows/{PurePosixPath(UPGRADE_WORKFLOW).name}")
        require(
            workflow.get("id") == qa["workflow_id"] and workflow.get("path") == UPGRADE_WORKFLOW,
            "Upgrade run must use the installed upgrade workflow",
        )
    run_id, attempt = qa["run_id"], qa["run_attempt"]
    run = github_json(f"{prefix}/runs/{run_id}/attempts/{attempt}")
    expected_run = {
        "id": run_id, "run_attempt": attempt, "status": "completed", "conclusion": "success",
        "event": "workflow_dispatch" if generic_upgrade else "push",
        "workflow_id": qa["workflow_id"], "path": qa["workflow_path"],
        "head_branch": qa["branch"], "head_sha": qa["commit"],
    }
    for key, expected in expected_run.items():
        require(run.get(key) == expected, f"QA run {run_id} has unexpected {key}")
    for key in ("repository", "head_repository"):
        identity = run.get(key) or {}
        require(
            identity.get("id") == repo_id and identity.get("full_name") == repository,
            f"QA run {run_id} has unexpected {key}",
        )

    pages = github_json(f"{prefix}/runs/{run_id}/attempts/{attempt}/jobs?per_page=100", paginate=True)
    jobs = [job for page in pages for job in page["jobs"]]
    require(pages and all(page["total_count"] == len(jobs) for page in pages), f"QA run {run_id} has incomplete jobs")
    uploader = {
        WINDOWS_POLICY[1]: "Windows client build and install QA",
        HISTORICAL_UPGRADE_POLICY[1]: "verify-candidate",
        UPGRADE_WORKFLOW: "upgrade",
    }[qa["workflow_path"]]
    for name in qa["required_jobs"]:
        matching = [job for job in jobs if job["name"] == name]
        require(
            len(matching) == 1 and matching[0]["status"] == "completed" and matching[0]["conclusion"] == "success",
            f"QA run {run_id} lacks a unique successful job: {name}",
        )

    artifact = github_json(f'{prefix}/artifacts/{qa["artifact_id"]}')
    expected_artifact = {
        "id": qa["artifact_id"], "name": qa["artifact_name"], "expired": False,
        "digest": "sha256:" + qa["archive_sha256"],
    }
    for key, expected in expected_artifact.items():
        require(artifact.get(key) == expected, f"QA artifact {qa['artifact_id']} has unexpected {key}")
    association = artifact.get("workflow_run") or {}
    expected_association = {
        "id": run_id, "repository_id": repo_id, "head_repository_id": repo_id,
        "head_sha": qa["commit"], "head_branch": qa["branch"],
    }
    for key, expected in expected_association.items():
        require(association.get(key) == expected, f"QA artifact has unexpected associated run {key}")
    upload_job = next(job for job in jobs if job["name"] == uploader)
    created = parse_github_timestamp(artifact["created_at"])
    require(
        parse_github_timestamp(upload_job["started_at"]) <= created <= parse_github_timestamp(upload_job["completed_at"]),
        "Artifact upload is outside the expected job's QA attempt",
    )
    return artifact["size_in_bytes"]


def parse_github_timestamp(value):
    require(matches(value, r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z"), "Invalid GitHub timestamp")
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def read_checked_zip(path, qa, size, members):
    require(0 < size <= MAX_ARCHIVE and path.stat().st_size == size, "Unexpected QA ZIP size")
    with path.open("rb") as stream:
        require(hashlib.file_digest(stream, "sha256").hexdigest() == qa["archive_sha256"], "QA ZIP SHA-256 mismatch")
    with zipfile.ZipFile(path) as archive:
        entries = archive.infolist()
        require(len(entries) == len({entry.filename for entry in entries}), "Duplicate QA ZIP entry")
        for entry in entries:
            name = PurePosixPath(entry.filename)
            type_bits = (entry.external_attr >> 16) & 0o170000
            require(
                not name.is_absolute() and ".." not in name.parts and "\\" not in entry.filename
                and type_bits in (0, 0o040000, 0o100000),
                "Unsafe QA ZIP entry",
            )
        result = {}
        for name, limit in members.items():
            entry = archive.getinfo(name)
            require(not entry.is_dir() and 0 < entry.file_size <= limit, f"Invalid QA ZIP member: {name}")
            result[name] = archive.read(entry)
        return result


def verify_candidate(request, candidate_zip, github_json):
    windows = request["windows_qa"]
    windows_size = verify_github(request, windows, github_json)
    exe = "SparkyLauncher.exe"
    installer = f"SparkyLauncher-Setup-{request['version']}.exe"
    candidate = read_checked_zip(
        candidate_zip, windows, windows_size, {f"dist/{exe}": MAX_FILE, f"installer/{installer}": MAX_FILE},
    )
    files = {exe: candidate[f"dist/{exe}"], installer: candidate[f"installer/{installer}"]}
    checksums = {exe: request["exe_sha256"], installer: request["installer_sha256"]}
    for name, contents in files.items():
        require(hashlib.sha256(contents).hexdigest() == checksums[name], f"Candidate SHA-256 mismatch: {name}")
    return files, checksums


def upgrade_evidence(request):
    windows = request["windows_qa"]
    evidence = {
        "qa_run": windows["run_id"], "qa_commit": windows["commit"], "artifact_id": windows["artifact_id"],
        "exe_sha256": request["exe_sha256"], "installer_sha256": request["installer_sha256"],
        "scope": "isolated-upgrade-test-only",
    }
    baseline = {
        "baseline_exe_sha256": request["baseline"]["exe_sha256"],
        "baseline_installer_sha256": request["baseline"]["installer_sha256"],
    }
    return evidence, baseline


def write_bundle(path, files):
    with zipfile.ZipFile(path, "w") as archive:
        for name, contents in files.items():
            entry = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, contents, compress_type=zipfile.ZIP_DEFLATED)


def make_upgrade_input(request, candidate_zip, output, github_json):
    files, _ = verify_candidate(request, candidate_zip, github_json)
    evidence, baseline = upgrade_evidence(request)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        bundle = Path(temp) / "upgrade-input.zip"
        write_bundle(bundle, {
            **files,
            "verified.json": json.dumps(evidence, sort_keys=True),
            "policy.json": json.dumps(baseline, sort_keys=True),
        })
        bundle.replace(output)


def prepare(request, candidate_zip, upgrade_zip, output, github_json):
    windows, upgrade = request["windows_qa"], request["upgrade_qa"]
    files, checksums = verify_candidate(request, candidate_zip, github_json)
    upgrade_size = verify_github(request, upgrade, github_json)
    members = {name: MAX_FILE for name in files}
    members.update({"verified.json": 32_768, "policy.json": 32_768})
    staged = read_checked_zip(upgrade_zip, upgrade, upgrade_size, members)
    expected_evidence, expected_baseline = upgrade_evidence(request)
    require(strict_json(staged["verified.json"]) == expected_evidence, "Upgrade evidence does not bind this candidate")
    require(strict_json(staged["policy.json"]) == expected_baseline, "Upgrade evidence baseline mismatch")
    for name, contents in files.items():
        require(staged[name] == contents, f"Upgrade-tested bytes differ: {name}")

    metadata = {
        "version": request["version"], "commit": windows["commit"], "run_id": str(windows["run_id"]),
        "artifact_id": windows["artifact_id"], "upgrade_run_id": upgrade["run_id"],
        "baseline_version": request["baseline"]["version"],
    }
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        bundle = Path(temp) / "bundle.zip"
        write_bundle(bundle, {
            **files,
            "SHA256SUMS": "".join(f"{digest}  {name}\n" for name, digest in checksums.items()),
            "release-meta.json": json.dumps(metadata, sort_keys=True),
        })
        safe_extract(bundle, Path(temp))
        bundle.replace(output)


def github_json(endpoint, *, paginate=False):
    command = ["gh", "api", endpoint]
    if paginate:
        command.extend(["--paginate", "--jq", "."])
    result = subprocess.run(command, check=False, capture_output=True)
    require(result.returncode == 0, "GitHub API metadata request failed")
    if paginate:
        return [strict_json(line) for line in result.stdout.splitlines()]
    return strict_json(result.stdout)


def candidate_file(request, qa, provided, temp):
    if provided is not None:
        return provided
    artifact_id = qa["artifact_id"]
    endpoint = f'repos/{request["repository"]}/actions/artifacts/{artifact_id}/zip'
    path = Path(temp) / f"{artifact_id}.zip"
    with path.open("wb") as stream:
        result = subprocess.run(["gh", "api", endpoint], check=False, stdout=stream, stderr=subprocess.DEVNULL)
    require(result.returncode == 0, f"Download failed for GitHub artifact {artifact_id}")
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--candidate-zip", type=Path)
    parser.add_argument("--upgrade-zip", type=Path)
    parser.add_argument(
        "--candidate-only", action="store_true", help="Prepare upgrade test inputs, which are not a release bundle",
    )
    args = parser.parse_args()
    try:
        require(not args.candidate_only or args.upgrade_zip is None, "--upgrade-zip is unavailable in candidate-only mode")
        request = load_request(args.request, candidate_only=args.candidate_only)
        with tempfile.TemporaryDirectory() as temp:
            candidate = candidate_file(request, request["windows_qa"], args.candidate_zip, temp)
            if args.candidate_only:
                make_upgrade_input(request, candidate, args.output, github_json)
            else:
                upgrade = candidate_file(request, request["upgrade_qa"], args.upgrade_zip, temp)
                prepare(request, candidate, upgrade, args.output, github_json)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as exc:
        parser.exit(1, f"Release request rejected: {exc}\n")
    print(f"Verified {'upgrade test inputs' if args.candidate_only else 'release bundle'} {args.output}")


if __name__ == "__main__":
    main()
