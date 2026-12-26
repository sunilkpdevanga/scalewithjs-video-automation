"""Offline channel cap handling and production workflow wiring."""
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace
import sys
import unittest
from unittest.mock import Mock, patch

from release import is_channel_upload_limit, UploadLimitExceeded, YouTube
import scheduled_release as sr
import upload_cooldown as uc

REPO = sr.REPO
NOW = datetime(2026, 12, 28, 10, tzinfo=timezone.utc)


class CooldownTests(unittest.TestCase):
    def marker(self, created=NOW - timedelta(hours=2), **changes):
        return dict(name=uc.MARKER, expired=False, created_at=created.isoformat(),
                    workflow_run=dict(id=12, repository_id=7, head_repository_id=7,
                                      head_branch="main"), **changes)

    def run_metadata(self, **changes):
        return dict(dict(id=12, path=".github/workflows/autonomous.yml", head_branch="main",
                         run_attempt=1, event="schedule", head_repository={"full_name": REPO},
                         repository={"full_name": REPO}), **changes)

    def test_exact_response_only(self):
        for reason, status, expected in [
            ("uploadLimitExceeded", 400, True), ("quotaExceeded", 403, False),
            ("dailyLimitExceeded", 403, False), ("invalidMetadata", 400, False),
            ("uploadLimitExceeded", 500, False), ("forbidden", 403, False),
        ]:
            err = SimpleNamespace(resp=SimpleNamespace(status=status),
                content=json.dumps({"error":{"errors":[{"reason":reason}]}}).encode())
            self.assertEqual(is_channel_upload_limit(err), expected)
        for bad in (b"uploadLimitExceeded", b"{}", b'{"error":{"errors":null}}'):
            self.assertFalse(is_channel_upload_limit(SimpleNamespace(resp=SimpleNamespace(status=400),content=bad)))
        self.assertFalse(is_channel_upload_limit(TimeoutError()))

    def test_insert_rejection_is_not_retried_or_mistaken_for_confirmation(self):
        class FakeHttpError(Exception):
            def __init__(self, reason):
                self.resp = SimpleNamespace(status=400)
                self.content = json.dumps({"error":{"errors":[{"reason":reason}]}}).encode()
        class FakeResumableUploadError(FakeHttpError):
            pass
        http = ModuleType("googleapiclient.http")
        http.MediaFileUpload = Mock()
        errors = ModuleType("googleapiclient.errors")
        errors.HttpError = FakeHttpError
        client = YouTube.__new__(YouTube)
        client.api = Mock()
        endpoint = client.api.videos.return_value
        with patch.dict(sys.modules, {"googleapiclient": ModuleType("googleapiclient"),
                "googleapiclient.http": http, "googleapiclient.errors": errors}):
            endpoint.insert.return_value.execute.side_effect = FakeResumableUploadError("uploadLimitExceeded")
            with self.assertRaises(UploadLimitExceeded):
                client.upload(Path("fixture.mp4"), {})
            endpoint.insert.return_value.execute.assert_called_once_with(num_retries=0)
            endpoint.list.assert_not_called()
            endpoint.insert.return_value.execute.side_effect = FakeResumableUploadError("invalidMetadata")
            with self.assertRaises(FakeHttpError):
                client.upload(Path("fixture.mp4"), {})
            self.assertEqual(endpoint.insert.return_value.execute.call_count, 2)
            endpoint.list.assert_not_called()

    def test_active_and_expired_markers(self):
        get = Mock(return_value=self.run_metadata())
        self.assertEqual(uc.active_until(NOW, [self.marker()], REPO, get), NOW + timedelta(hours=22))
        self.assertIsNone(uc.active_until(NOW, [self.marker(NOW - timedelta(hours=24))], REPO, get))
        self.assertIsNone(uc.active_until(NOW, [self.marker(NOW + timedelta(seconds=5))], REPO, get))
        self.assertEqual(get.call_count, 1)
        self.assertEqual(uc.active_until(uc.INITIAL_REJECTION, [], REPO, get),
                         uc.INITIAL_REJECTION + uc.COOLDOWN)
        self.assertIsNone(uc.active_until(uc.INITIAL_REJECTION + uc.COOLDOWN, [], REPO, get))

    def test_untrusted_marker_ignored(self):
        get = Mock()
        for marker in (dict(self.marker(), name="another-artifact"),
                       dict(self.marker(), expired=True),
                       dict(self.marker(), workflow_run=dict(id=12, head_branch="fork")),
                       dict(self.marker(), workflow_run=dict(id=12, head_branch="main",
                            repository_id=7, head_repository_id=8))):
            self.assertIsNone(uc.active_until(NOW, [marker], REPO, get))
        get.assert_not_called()
        for invalid in (dict(event="pull_request"), dict(path=".github/workflows/other.yml"),
                        dict(run_attempt=2), dict(head_repository={"full_name":"other/repo"})):
            get.return_value = self.run_metadata(**invalid)
            self.assertIsNone(uc.active_until(NOW, [self.marker()], REPO, get))

    def test_prepare_gates_then_resumes(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            env = dict(GITHUB_REPOSITORY=REPO, GITHUB_OUTPUT=str(root/"output"),
                       GITHUB_STEP_SUMMARY=str(root/"summary"))
            with patch.object(uc.subprocess, "check_output", side_effect=[
                    json.dumps([{"artifacts":[self.marker()]}]), json.dumps(self.run_metadata()),
                    json.dumps([{"artifacts":[self.marker()]}])]) as api:
                self.assertEqual(uc.check(env, NOW), NOW + timedelta(hours=22))
                self.assertIn("allowed=false", (root/"output").read_text())
                self.assertIn("Skipping publication", (root/"summary").read_text())
                self.assertIsNone(uc.check(env, NOW + timedelta(hours=23)))
                self.assertTrue((root/"output").read_text().endswith("allowed=true\n"))
                self.assertIn("--slurp", api.call_args_list[0].args[0])
            (root/"output").unlink()
            with patch.object(uc.subprocess, "check_output", side_effect=subprocess.TimeoutExpired("gh",45)):
                with self.assertRaises(subprocess.TimeoutExpired):
                    uc.check(env, NOW)
            self.assertFalse((root/"output").exists())

    def test_deferred_publisher_does_not_create_receipt_or_retry(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            env = dict(GITHUB_REPOSITORY=REPO, GITHUB_EVENT_NAME="schedule",
                GITHUB_REF="refs/heads/main", GITHUB_RUN_ATTEMPT="1", GITHUB_SHA="a"*40,
                GITHUB_RUN_ID="12", ARTIFACT_ID="42", RENDER_SHA256="b"*64,
                VIDEO_SLOT="2026-12-28-14", GITHUB_OUTPUT=str(root/"output"),
                GITHUB_STEP_SUMMARY=str(root/"summary"))
            topic = {"topic_source":"catalog_random"}
            record = dict(source=env["GITHUB_SHA"], artifact_id=env["ARTIFACT_ID"],
                          sha256=env["RENDER_SHA256"], slot=env["VIDEO_SLOT"], episode=topic)
            (root/"record.json").write_text(json.dumps(record))
            (root/"trend-evidence.json").write_text(json.dumps(topic))
            old = Path.cwd()
            try:
                os.chdir(root)
                with (patch.object(sr,"FOLDER",root), patch.object(sr,"RECORD",root/"record.json"),
                      patch.object(sr,"validate_release",return_value=record),
                      patch.object(sr,"verify_evidence"), patch("cinematic_policy.verify_folder"), patch.object(sr,"YouTube"),
                      patch.object(sr,"publish",side_effect=UploadLimitExceeded()) as publish):
                    self.assertIsNone(sr.publish_verified(env))
                    publish.assert_called_once()
                    self.assertEqual((root/"output").read_text(),"upload_deferred=true\n")
                    marker=json.loads((root/"youtube-upload-limit.json").read_text())
                    self.assertEqual(marker["artifact_id"],"42")
                    self.assertEqual(marker["reason"],"uploadLimitExceeded")
                    self.assertIn("Publication deferred",(root/"summary").read_text())
                    # Non-limit errors still fail, without a second upload.
                    (root/"output").unlink()
                    publish.side_effect=TimeoutError()
                    with self.assertRaises(TimeoutError):
                        sr.publish_verified(env)
                    self.assertFalse((root/"output").exists())
            finally:
                os.chdir(old)

    def test_workflow_wiring(self):
        root = Path(__file__).parent / ".github/workflows"
        generate = (root/"cinematic-attempt.yml").read_text()
        publish = (root/"autonomous.yml").read_text()
        self.assertNotIn("steps.upload_cooldown",generate)
        self.assertNotIn("python upload_cooldown.py",generate)
        self.assertIn("steps.artifact.outputs.artifact-url",generate)
        self.assertIn("output/short.mp4",generate)
        self.assertIn("default: false",publish.split("validate_only:",1)[1].split("schedule:",1)[0])
        self.assertIn("!(github.event_name == 'workflow_dispatch' && inputs.validate_only)",publish)
        self.assertLess(publish.index("id: upload_cooldown"),publish.index("id: release"))
        self.assertIn("steps.upload_cooldown.outputs.allowed == 'true'",publish.split("Publish the audited video on ScaleWithJS",1)[1].split("id: release",1)[0])
        self.assertIn("artifacts/$ARTIFACT_ID",publish)
        self.assertIn("steps.release.outputs.upload_deferred == 'true'", publish)
        self.assertIn("name: " + uc.MARKER, publish)
        # Existing receipt and email still require an actual confirmed ID.
        self.assertGreaterEqual(publish.count("if: steps.release.outputs.video_id != ''"), 3)
        self.assertEqual(publish.count("- cron: '30 "), 12)


if __name__ == "__main__":
    unittest.main()
