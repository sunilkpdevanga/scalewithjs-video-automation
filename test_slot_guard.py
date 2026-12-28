import unittest
import json
from datetime import datetime
from unittest.mock import patch
from slot_guard import current_slot, identify, IST, validate_request, overlapping_run


class GuardTests(unittest.TestCase):
    def test_full_check_never_claims_a_public_slot(self):
        now=datetime(2026,12,24,14,15,tzinfo=IST)
        env=dict(GITHUB_EVENT_NAME="push",GITHUB_RUN_ID="93",CHECK_ONLY="true")
        self.assertEqual(identify(now,env),"2026-12-24-14-manual-93")
        from pathlib import Path
        workflow=Path(".github/workflows/autonomous.yml").read_text()
        gates=[line for line in workflow.splitlines() if "if: always()" in line and "needs.primary" in line]
        self.assertGreaterEqual(len(gates),3)
        for line in gates:
            self.assertIn("!(github.event_name == 'push' && startsWith(github.event.head_commit.message, '[render-check]'))",line)

        fallback,publish,exhausted=gates
        for gate in (fallback,exhausted):
            self.assertIn("'[render-check] full '",gate)
            self.assertIn("needs.primary.outputs.artifact == ''",gate)
        self.assertNotIn("'[render-check] full '",publish)
        self.assertIn("needs.fallback.outputs.artifact == ''",exhausted)
        self.assertIn("inputs.validate_only",exhausted)

    @patch("slot_guard.Path.exists",return_value=True)
    def test_delayed_schedule_after_backup(self,exists):
        env=dict(GITHUB_EVENT_NAME="schedule",CRON="30 8 * * *")
        self.assertEqual(identify(datetime(2026,12,24,14,18,tzinfo=IST),env),"")

    def test_backup_only_for_missing_or_failed_before_upload(self):
        from slot_guard import backup_blocker
        run=dict(id=1,head_branch="main",event="schedule",created_at="2026-12-24T08:32:00Z",
                 status="completed",conclusion="failure")
        job=dict(name="4. Public YouTube upload and email",conclusion="skipped")
        def check(runs):
            return backup_blocker("2026-12-24-14",dict(id=2),runs,lambda _:dict(jobs=[job],total_count=1))
        self.assertIsNone(check([]))
        self.assertIsNone(check([run]))
        self.assertIsNone(check([dict(run,created_at="2026-12-24T02:30:00Z",conclusion="success")]))
        for change in [dict(status="queued"),dict(conclusion="success"),dict(event="push"),
                       dict(conclusion="cancelled"),dict(event="workflow_dispatch")]:
            self.assertEqual(check([dict(run,**change)]),1)
        job.update(conclusion="failure")
        self.assertEqual(check([run]),1)
        for result in ["success","failure","cancelled","skipped"]:
            job.update(steps=[dict(name="Publish the audited video on ScaleWithJS",conclusion=result)])
            self.assertEqual(check([run]),None if result=="skipped" else 1)

    def test_windows(self):
        for hour in range(24):
            now=datetime(2026,12,24,hour,15,tzinfo=IST)
            start=next((h for h in (8,14,20) if h<=hour<h+2),None)
            if start is None:
                self.assertRaises(ValueError,current_slot,now)
            else:
                self.assertEqual(current_slot(now),f"2026-12-24-{start:02}")

    @patch("slot_guard.Path.exists",return_value=False)
    @patch("slot_guard.validate_request")
    def test_completed_job_without_upload_can_retry(self, validate, exists):
        now=datetime(2026,12,24,20,17,tzinfo=IST)
        for trigger in ("push", "schedule"):
            env=dict(GITHUB_EVENT_NAME=trigger,CRON="30 14 * * *")
            self.assertEqual(identify(now,env),"2026-12-24-20")

    def test_expired_cron_cannot_claim_another_slot(self):
        env=dict(GITHUB_EVENT_NAME="schedule",CRON="30 14 * * *")
        for h in (0,8,13,14,22):
            self.assertEqual(identify(datetime(2026,12,26,h,4,tzinfo=IST),env),"")
        with self.assertRaisesRegex(ValueError,"Unknown schedule"):
            identify(datetime(2026,12,26,8,4,tzinfo=IST),dict(env,CRON="bad"))

    def test_skip_triggers_created_during_earlier_active_workflow(self):
        current=dict(id=2,created_at="2026-12-26T10:00:00Z")
        prior=dict(id=1,head_branch="main",event="schedule",created_at="2026-12-26T08:00:00Z",
                   run_started_at="2026-12-26T08:02:00Z",updated_at="2026-12-26T10:15:00Z",status="completed")
        self.assertEqual(overlapping_run(current,[prior]),1)
        check=dict(prior,event="push",display_title="[render-check] Native scene verification")
        self.assertIsNone(overlapping_run(current,[check]))
        self.assertEqual(overlapping_run(current,[check,prior]),1)
        self.assertEqual(overlapping_run(current,[dict(check,event="schedule")]),1)
        self.assertIsNone(overlapping_run(current,[dict(prior,updated_at="2026-12-26T09:59:00Z")]))
        self.assertIsNone(overlapping_run(current,[dict(prior,run_started_at="2026-12-26T10:01:00Z")]))
        self.assertIsNone(overlapping_run(current,[dict(prior,event="pull_request")]))
        self.assertIsNone(overlapping_run(current,[dict(prior,id=2)]))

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

    @patch("slot_guard.git")
    @patch("slot_guard.Path.read_text")
    def test_protected_branch_merge(self,read,git):
        env=dict(GITHUB_REF="refs/heads/main",GITHUB_RUN_ATTEMPT="1",GITHUB_SHA="merge",GITHUB_EVENT_PATH="payload")
        slot="2026-12-28-20"
        path="A\tqueue/slots/"+slot+".txt"
        for lineage,changes,allowed in [
            ("merge old feature",path,True),
            ("merge feature old",path,False),
            ("merge old feature other",path,False),
            ("merge old feature",path+"\nM\tscript.py",False),
            ("merge old feature",path.replace("A","M"),False),
        ]:
            with self.subTest(lineage=lineage,changes=changes):
                read.side_effect=['{"before":"old"}',slot]
                git.side_effect=["merge",lineage,changes]
                if allowed:
                    validate_request(env,slot)
                else:
                    self.assertRaises(ValueError,validate_request,env,slot)
