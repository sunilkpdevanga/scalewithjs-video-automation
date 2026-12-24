import base64
import json
import unittest
from unittest.mock import patch

import scheduled_release as sr
from daily_publish import CHANNEL

class Review(unittest.TestCase):
    def test_only_main_schedule(self):
        env = dict(GITHUB_REPOSITORY=sr.REPO, GITHUB_EVENT_NAME="schedule",
                   GITHUB_REF="refs/heads/main", GITHUB_RUN_ATTEMPT="1",
                   GITHUB_SHA="a"*40, ARTIFACT_ID="42", GITHUB_RUN_ID="71")
        self.assertEqual(sr.context(env), ("a"*40, "42", "71"))
        self.assertEqual(sr.context(dict(env,GITHUB_EVENT_NAME="workflow_dispatch")), ("a"*40, "42", "71"))
        self.assertRaises(ValueError,sr.context,dict(env,GITHUB_EVENT_NAME="workflow_dispatch",GITHUB_REF="refs/heads/dev"))
        for key,value in [("GITHUB_EVENT_NAME","pull_request"),("GITHUB_RUN_ATTEMPT","2")]:
            self.assertRaises(ValueError, sr.context, {**env,key:value})

    @patch.dict("os.environ", VIDEO_SLOT="2026-12-24-13")
    @patch("scheduled_release.subprocess.check_output", return_value=b"")
    @patch("scheduled_release.api")
    def test_record(self, api, log):
        source = "a"*40
        record = dict(source=source, slot="2026-12-24-13", channel=CHANNEL, visibility="public",
                      artifact_id="42", sha256="f"*64, episode={}, audio_reviewed=True,
                      visuals_reviewed=True, metadata_reviewed=True, rights_checked=True)
        api.return_value = json.dumps(dict(content=base64.b64encode(json.dumps(record).encode()).decode()))
        commit = dict(parents=[dict(sha=source)], files=[dict(filename="reviews/2026-12-24-13.json",status="added",sha="b"*40)])
        now = sr.datetime(2026,12,24,13,30,tzinfo=sr.IST)
        self.assertEqual(sr.approved(commit,source,"42",now), record)
        self.assertRaises(ValueError,sr.approved,commit,source,"43",now)
        log.return_value=b"prior"
        self.assertRaises(ValueError,sr.approved,commit,source,"42",now)
