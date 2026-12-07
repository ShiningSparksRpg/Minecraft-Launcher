from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import hashlib
import json
from automatic_release_gate import check_candidate, has_main_rules, current_online_version, verify_archive

class GateTests(unittest.TestCase):
    def setUp(self):
        self.payload=b"fixture"
        self.pin={"version":"1.0.26","commit":"a"*40,"digest":hashlib.sha256(self.payload).hexdigest(),"run_id":12,"artifact_id":33}
        self.run={"id":12,"head_sha":"a"*40,"workflow_id":443812793,"status":"completed","conclusion":"success","event":"push",
                  "head_branch":"qa/launcher-1.0.26-domain-transition","head_repository":{"full_name":"ShiningSparksRpg/Minecraft-Launcher"}}
        self.artifact={"id":33,"expired":False,"name":"SparkyLauncher-1.0.26-domain-QA","digest":"sha256:"+self.pin["digest"],
                       "workflow_run":{"id":12,"head_sha":"a"*40},"size_in_bytes":len(self.payload)}
        self.jobs=[{"name":"windows-no-publish","status":"completed","conclusion":"success","steps":[{"name":"Install and verify the exact candidate","status":"completed","conclusion":"success"}]}]

    def test_exact_pins_checks_and_archive(self):
        digest=check_candidate(self.pin,self.run,self.artifact,self.jobs)
        with tempfile.TemporaryDirectory() as work:
            path=Path(work)/"candidate.zip"
            path.write_bytes(self.payload)
            verify_archive(path,digest)
            path.write_bytes(b"fixture-modified")
            with self.assertRaises(ValueError):verify_archive(path,digest)

    def test_no_forks_missing_install_or_expired_file(self):
        with self.assertRaises(ValueError):check_candidate(self.pin,dict(self.run,head_repository={"full_name":"fork/Launcher"}),self.artifact,self.jobs)
        with self.assertRaises(ValueError):check_candidate(self.pin,self.run,dict(self.artifact,expired=True),self.jobs)
        with self.assertRaises(ValueError):check_candidate(self.pin,self.run,self.artifact,[dict(self.jobs[0],steps=[])])

    def test_main_needs_native_rules_and_active_status_check(self):
        rules=[{"type":"pull_request"},{"type":"non_fast_forward"},{"type":"required_status_checks","parameters":{"required_status_checks":[{"context":"launcher-release-checks"}]}}]
        self.assertTrue(has_main_rules({"name":"main","protected":True},rules))
        self.assertFalse(has_main_rules({"name":"main","protected":False},rules))
        self.assertFalse(has_main_rules({"name":"main","protected":True},rules[:-1]))

    def test_legacy_or_redirect_manifest_not_accepted(self):
        with tempfile.TemporaryDirectory() as work:
            path=Path(work)/"live.json"
            payload={"version":"1.0.25","url":"https://sparky-project.online/launcher/releases/1.0.25/SparkyLauncher-Setup-1.0.25.exe"}
            def write():path.write_text(json.dumps({"payload":payload,"signature":"fixture"}))
            write()
            with patch("automatic_release_gate.verify_signature") as signature:
                self.assertEqual(current_online_version(200,path),(1,0,25))
                signature.assert_called_once()
                with self.assertRaises(ValueError):current_online_version(302,path)
                payload["url"]=payload["url"].replace("sparky-project.online","sparky-monitoring.ru")
                write()
                with self.assertRaises(ValueError):current_online_version(200,path)

if __name__=="__main__":
    unittest.main()
