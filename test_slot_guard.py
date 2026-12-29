import unittest
import json
from datetime import datetime
from unittest.mock import patch
from slot_guard import identify, IST, validate_request, uncertain_upload


class GuardTests(unittest.TestCase):
    def test_full_check_never_claims_a_public_slot(self):
        now=datetime(2026,12,24,14,15,tzinfo=IST)
        env=dict(GITHUB_EVENT_NAME="push",GITHUB_RUN_ID="93",CHECK_ONLY="true")
        self.assertEqual(identify(now,env),"2026-12-24-14-manual-93")
        from pathlib import Path
        workflow=Path(".github/workflows/autonomous.yml").read_text()
        self.assertIn("  queue: max",workflow)
        self.assertNotIn("cancel-in-progress: true",workflow)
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

    @patch("slot_guard.subprocess.check_output",return_value="2026-12-29T09:48:55Z")
    def test_delayed_cron_retains_08_even_after_another_day_in_queue(self,api):
        env=dict(GITHUB_EVENT_NAME="schedule",CRON="30 2 * * *",GH_TOKEN="test",
                 GITHUB_REPOSITORY="org/project",GITHUB_RUN_ID="52494605413")
        with patch("slot_guard.Path.exists",return_value=True):
            slot=identify(datetime(2026,12,30,16,0,tzinfo=IST),env)
        self.assertEqual(slot,"2026-12-29-08")
        self.assertIsNone(uncertain_upload(env,slot))
        api.assert_called_once()

    def test_backup_blocks_uncertain_upload_for_same_cron_only(self):
        from slot_guard import backup_blocker
        run=dict(id=1,head_branch="main",event="schedule",created_at="2026-12-24T08:32:00Z",
                 status="completed",conclusion="failure",display_title="IST slot 30 8 * * *")
        job=dict(name="4. Public YouTube upload and email",conclusion="skipped")
        def check(runs):
            return backup_blocker("2026-12-24-14",dict(id=2),runs,lambda _:dict(jobs=[job],total_count=1))
        self.assertIsNone(check([]))
        self.assertIsNone(check([run]))
        self.assertIsNone(check([dict(run,created_at="2026-12-24T02:30:00Z",conclusion="success")]))
        for change in [dict(status="queued"),dict(conclusion="success"),dict(event="push"),
                       dict(conclusion="cancelled"),dict(event="workflow_dispatch")]:
            self.assertIsNone(check([dict(run,**change)]))
        job.update(conclusion="failure")
        self.assertIsNone(check([dict(run,display_title="IST slot 30 2 * * *")]))
        self.assertEqual(check([run]),1)
        for result in ["success","failure","cancelled","skipped"]:
            job.update(steps=[dict(name="Publish the audited video on ScaleWithJS",conclusion=result)])
            self.assertEqual(check([run]),None if result=="skipped" else 1)

    @patch("slot_guard.git",return_value="queue/slots/2026-12-24-20.txt")
    @patch("slot_guard.validate_request")
    def test_delayed_backup_is_bound_to_commit(self,validate,git):
        env=dict(GITHUB_EVENT_NAME="push")
        self.assertEqual(identify(datetime(2026,12,25,15,17,tzinfo=IST),env),"2026-12-24-20")
        validate.assert_called_once_with(env,"2026-12-24-20")
        with self.assertRaises(ValueError):
            identify(datetime(2026,12,24,19,59,tzinfo=IST),env)
        git.return_value="queue/slots/2026-12-24-20.txt\nother.py"
        with self.assertRaises(ValueError):
            identify(datetime(2026,12,25,15,17,tzinfo=IST),env)

    def test_delayed_cron_cannot_claim_another_slot(self):
        env=dict(GITHUB_EVENT_NAME="schedule",CRON="30 14 * * *")
        for h in (0,8,13,14,22):
            self.assertEqual(identify(datetime(2026,12,26,h,4,tzinfo=IST),env),
                             "2026-12-25-20" if h<20 else "2026-12-26-20")
        with self.assertRaisesRegex(ValueError,"Unknown schedule"):
            identify(datetime(2026,12,26,8,4,tzinfo=IST),dict(env,CRON="bad"))

    def test_late_run_through_publication_gates(self):
        from fallback_slot import retry_slot
        from parallel_render import worker_seconds
        from daily_publish import validate_release,CHANNEL
        slot=identify(datetime(2026,12,29,15,18,tzinfo=IST),
                      dict(GITHUB_EVENT_NAME="schedule",CRON="30 2 * * *"))
        self.assertEqual(slot,"2026-12-29-08")
        later=datetime(2026,12,30,1,0,tzinfo=IST)
        self.assertEqual(retry_slot(slot,later),slot)
        self.assertEqual(worker_seconds(slot,later),6000)
        record=dict(slot=slot,channel=CHANNEL,visibility="public",source="a"*40,
                    artifact_id="42",sha256="f"*64)
        self.assertEqual(validate_release(record,later,active_run=True),record)
        with self.assertRaises(ValueError):validate_release(record,later)
        for bad in ("2026-12-30-08","2026-12-29-13"):
            with self.assertRaises(ValueError):
                validate_release(dict(record,slot=bad),later,active_run=True)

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
