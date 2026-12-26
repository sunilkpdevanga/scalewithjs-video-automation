import unittest
import json
from datetime import datetime
from unittest.mock import patch
from slot_guard import current_slot, identify, IST, validate_request


class GuardTests(unittest.TestCase):
    def test_windows(self):
        for hour in range(24):
            now=datetime(2026,12,24,hour,15,tzinfo=IST)
            self.assertEqual(current_slot(now),f"2026-12-24-{hour//2*2:02}")

    @patch("slot_guard.validate_request")
    def test_completed_job_without_upload_can_retry(self, validate):
        now=datetime(2026,12,24,20,17,tzinfo=IST)
        for trigger in ("push", "schedule"):
            env=dict(GITHUB_EVENT_NAME=trigger,CRON="30 14 * * *")
            self.assertEqual(identify(now,env),"2026-12-24-20")

    def test_actual_delayed_cron_uses_current_slot(self):
        env=dict(GITHUB_EVENT_NAME="schedule",CRON="30 22 * * *")
        self.assertEqual(identify(datetime(2026,12,26,8,4,tzinfo=IST),env),"2026-12-26-08")
        # A second delayed trigger targets the same slot, so the existing
        # channel duplicate protection prevents a second publication.
        self.assertEqual(identify(datetime(2026,12,26,8,59,tzinfo=IST),dict(env,CRON="30 20 * * *")),"2026-12-26-08")
        self.assertEqual(identify(datetime(2026,12,26,0,4,tzinfo=IST),env),"2026-12-26-00")
        with self.assertRaisesRegex(ValueError,"Unknown schedule"):
            identify(datetime(2026,12,26,8,4,tzinfo=IST),dict(env,CRON="bad"))

    @patch("slot_guard.git")
    @patch("slot_guard.Path.read_text")
    def test_only_one_new_request(self,read,git):
        env=dict(GITHUB_REF="refs/heads/main",GITHUB_RUN_ATTEMPT="1",GITHUB_SHA="new",GITHUB_EVENT_PATH="payload")
        slot="2026-12-24-20"
        path="A\tqueue/slots/"+slot+".txt"
        read.side_effect=['{"before":"old"}',slot,'{"before":"old"}']
        git.side_effect=["new","new old",path,"new","new old",path+"\nM\tfoo.py"]
        validate_request(env,slot)
        self.assertRaises(ValueError,validate_request,env,slot)
