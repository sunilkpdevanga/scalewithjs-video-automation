import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import scheduled_release as sr
from daily_publish import CHANNEL

class ScheduledRelease(unittest.TestCase):
    def test_only_main_schedule(self):
        env = dict(GITHUB_REPOSITORY=sr.REPO, GITHUB_EVENT_NAME="schedule",
                   GITHUB_REF="refs/heads/main", GITHUB_RUN_ATTEMPT="1",
                   GITHUB_SHA="a"*40, ARTIFACT_ID="42", GITHUB_RUN_ID="71")
        self.assertEqual(sr.context(env), ("a"*40, "42", "71"))
        self.assertEqual(sr.context(dict(env,GITHUB_EVENT_NAME="workflow_dispatch")), ("a"*40, "42", "71"))
        self.assertRaises(ValueError,sr.context,dict(env,GITHUB_EVENT_NAME="workflow_dispatch",GITHUB_REF="refs/heads/dev"))
        for key,value in [("GITHUB_EVENT_NAME","pull_request"),("GITHUB_RUN_ATTEMPT","2")]:
            self.assertRaises(ValueError, sr.context, {**env,key:value})

    def test_requires_actual_topic_source(self):
        for source in ("trending","catalog_random"):
            sr.require_topic_source({"topic_source":source},{"topic_source":source})
        for topic,evidence in [({},{}),({"topic_source":"trending"},{"topic_source":"catalog_random"})]:
            with self.assertRaisesRegex(ValueError,"topic source"):sr.require_topic_source(topic,evidence)

    @patch.object(sr, "verify_evidence")
    def test_prepares_same_run_artifact_for_direct_publication(self, verify_evidence):
        source, digest, slot = "a" * 40, "f" * 64, "2026-12-24-12"
        env = dict(GITHUB_REPOSITORY=sr.REPO, GITHUB_EVENT_NAME="schedule",
                   GITHUB_REF="refs/heads/main", GITHUB_RUN_ATTEMPT="1",
                   GITHUB_SHA=source, ARTIFACT_ID="42", GITHUB_RUN_ID="71",
                   VIDEO_SLOT=slot, RENDER_SHA256=digest)
        topic = dict(title="A new Short", description="An explanation", slot=slot,topic_source="catalog_random")
        run = dict(event="schedule")
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            record_path = folder / "verified-record.json"
            (folder / "review.json").write_text(json.dumps(dict(topic=topic)))
            (folder / "trend-evidence.json").write_text(json.dumps(dict(selected={"source": "fixture"},topic_source="catalog_random")))
            with (patch.object(sr, "FOLDER", folder), patch.object(sr, "RECORD", record_path),
                  patch.object(sr, "download", return_value=run) as download,
                  patch.object(sr, "verify_source") as verify,
                  patch("cinematic_policy.verify_folder"),
                  patch.object(sr, "datetime", wraps=sr.datetime) as clock):
                clock.now.return_value = sr.datetime(2026, 12, 24, 12, 30, tzinfo=sr.IST)
                sr.prepare(env)
                record = json.loads(record_path.read_text())
                self.assertEqual(record["episode"], topic)
                self.assertEqual(record["channel"], CHANNEL)
                self.assertEqual(record["visibility"], "public")
                self.assertNotIn("audio_reviewed", record)
                download.assert_called_once_with("42", digest, folder, scheduled=True, active_id="71")
                verify.assert_called_once_with(run, record, folder, slot_request=False)
                verify_evidence.assert_called_once_with(topic, {"selected": {"source": "fixture"},"topic_source":"catalog_random"}, clock.now.return_value.timestamp())
                record_path.unlink()
                run["event"] = "workflow_dispatch"
                with self.assertRaisesRegex(ValueError, "Trigger mismatch"):
                    sr.prepare(env)
                self.assertFalse(record_path.exists())

