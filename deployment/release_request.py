"""Validate a version-independent, immutable release request before promotion."""
import re
from dataclasses import dataclass

QA_WORKFLOW_ID = 441321341
QA_BRANCH = "integration/sparkyfriends-launcher-qa"
_SHA = re.compile(r"[0-9a-f]{64}")
_COMMIT = re.compile(r"[0-9a-f]{40}")
_VERSION = re.compile(r"(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})")


def version_tuple(value):
    if not isinstance(value, str) or not _VERSION.fullmatch(value):
        raise ValueError("Invalid release version")
    return tuple(map(int, value.split(".")))


def positive_id(value):
    return type(value) is int and 0 < value < 2**63


@dataclass(frozen=True)
class ReleaseRequest:
    version: str
    baseline: str
    qa_run: int
    artifact_id: int
    commit: str
    archive_sha256: str
    installer_sha256: str
    exe_sha256: str

    @classmethod
    def parse(cls, raw):
        if not isinstance(raw, dict) or set(raw) != set(cls.__dataclass_fields__):
            raise ValueError("Unexpected release request fields")
        request = cls(**raw)
        if version_tuple(request.version) <= version_tuple(request.baseline):
            raise ValueError("Release must advance the baseline")
        for value in (request.qa_run, request.artifact_id):
            if not positive_id(value):
                raise ValueError("Invalid GitHub identifier")
        if not isinstance(request.commit, str) or not _COMMIT.fullmatch(request.commit):
            raise ValueError("Invalid commit")
        for value in (request.archive_sha256, request.installer_sha256, request.exe_sha256):
            if not isinstance(value, str) or not _SHA.fullmatch(value):
                raise ValueError("Invalid SHA-256")
        return request

    def validate_provenance(self, run, artifact, public_version):
        if public_version != self.baseline:
            raise ValueError("Signed public baseline has changed")
        checks = (
            run.get("id") == self.qa_run,
            run.get("workflow_id") == QA_WORKFLOW_ID,
            run.get("head_branch") == QA_BRANCH,
            run.get("head_sha") == self.commit,
            run.get("event") == "push",
            run.get("status") == "completed",
            run.get("conclusion") == "success",
            artifact.get("id") == self.artifact_id,
            artifact.get("expired") is False,
            artifact.get("name") == f"SparkyLauncher-{self.version}-Windows-QA",
            artifact.get("digest") == "sha256:" + self.archive_sha256,
            isinstance(artifact.get("workflow_run"), dict),
        )
        if not all(checks):
            raise ValueError("Untrusted QA run or artifact")
        source = artifact["workflow_run"]
        if source.get("id") != self.qa_run or source.get("head_sha") != self.commit or source.get("head_branch") != QA_BRANCH:
            raise ValueError("Artifact does not belong to the approved QA run")
