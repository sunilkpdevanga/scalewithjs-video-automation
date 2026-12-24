import unittest
import json
from datetime import datetime
from unittest.mock import patch
from slot_guard import current_slot, identify, IST, validate_request


class GuardTests(unittest.TestCase):
    def test_windows(self):
        for hour in range(24):
            now=datetime(2026,12,24,hour,15,tzinfo=IST)
            if hour in (8,9,13,14,20,21):
                self.assertEqual(current_slot(now),f"2026-12-24-{max(h for h in [8,13,20] if h<=hour):02}")
            else:
                self.assertRaises(ValueError,current_slot,now)

    @patch("slot_guard.subprocess.check_output")
    @patch("slot_guard.validate_request")
    def test_both_orders(self,validate,api):
        now=datetime(2026,12,24,20,17,tzinfo=IST)
        for trigger,other in (("push","schedule"),("schedule","push")):
            env=dict(GITHUB_EVENT_NAME=trigger,GITHUB_REPOSITORY="owner/repo",GITHUB_RUN_ID="2",CRON="30 14 * * *")
            previous=dict(event=other,id=1,head_branch="main",created_at="2026-12-24T14:30:04Z",status="completed")
            api.return_value=json.dumps(dict(workflow_runs=[dict(id=2),previous]))
            self.assertEqual(identify(now,env),"")
            previous["created_at"]="2026-12-24T07:30:04Z"
            api.return_value=json.dumps(dict(workflow_runs=[dict(id=2),previous]))
            self.assertEqual(identify(now,env),"2026-12-24-20")
            api.return_value='{"workflow_runs":[]}'
            self.assertRaises(ValueError,identify,now,env)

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
