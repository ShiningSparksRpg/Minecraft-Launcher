import unittest
from deployment.release_request import ReleaseRequest, QA_BRANCH, QA_WORKFLOW_ID


class ReleaseRequestTests(unittest.TestCase):
    def setUp(self):
        self.raw = dict(version="1.0.24", baseline="1.0.23", qa_run=12,
                        artifact_id=34, commit="a"*40, archive_sha256="b"*64,
                        installer_sha256="c"*64, exe_sha256="d"*64)
        self.run = dict(id=12, workflow_id=QA_WORKFLOW_ID, head_branch=QA_BRANCH,
                        head_sha="a"*40, event="push", status="completed", conclusion="success")
        self.artifact = dict(id=34, expired=False, name="SparkyLauncher-1.0.24-Windows-QA",
                             digest="sha256:"+"b"*64,
                             workflow_run=dict(id=12, head_sha="a"*40, head_branch=QA_BRANCH))

    def test_valid(self):
        ReleaseRequest.parse(self.raw).validate_provenance(self.run,self.artifact,"1.0.23")

    def test_invalid_request(self):
        for changes in (dict(version="1.0.23"),dict(version="1.0.22"),
                        dict(version="../1.0.24"),dict(version="01.0.24"),
                        dict(qa_run=True),dict(artifact_id=0),dict(commit="bad"),
                        dict(archive_sha256="bad"),dict(extra=True)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                ReleaseRequest.parse(dict(self.raw,**changes))

    def test_stale_baseline(self):
        with self.assertRaises(ValueError):
            ReleaseRequest.parse(self.raw).validate_provenance(self.run,self.artifact,"1.0.25")

    def test_wrong_workflow_or_unsuccessful_run(self):
        for changes in (dict(conclusion="failure"),dict(status="in_progress"),
                        dict(workflow_id=1),dict(head_branch="main"),dict(head_sha="b"*40),
                        dict(event="pull_request"),dict(id=13)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                ReleaseRequest.parse(self.raw).validate_provenance(dict(self.run,**changes),self.artifact,"1.0.23")

    def test_wrong_artifact(self):
        for changes in (dict(expired=True),dict(id=35),dict(digest="sha256:"+"c"*64),
                        dict(name="SparkyLauncher-1.0.23-Windows-QA"),
                        dict(workflow_run=dict(id=13,head_sha="a"*40,head_branch=QA_BRANCH))):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                ReleaseRequest.parse(self.raw).validate_provenance(self.run,dict(self.artifact,**changes),"1.0.23")


if __name__ == "__main__":
    unittest.main()
