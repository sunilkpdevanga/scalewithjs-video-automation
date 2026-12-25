import json
import os
import unittest
from datetime import datetime
from unittest.mock import patch

from episode_generator import KEYS, repair_narration, compile_episode, validate, IST
from episode_policy import apply_format, video_format, watch_url
from notify_stage import receipt
from render import episode_tempo
from slot_guard import identify, prior_run


class Delivery(unittest.TestCase):
    def test_failed_run_lengths_and_long_form_need_no_rewrite(self):
        for count in (60,63,64,92,94,140,520):
            words=["word"+chr(97+i//26)+chr(97+i%26) for i in range(count)]
            draft={k:" ".join(words[i::10]) for i,k in enumerate(KEYS)}
            with patch("episode_generator.model_json") as model:
                self.assertEqual(repair_narration(draft,[],1),draft)
                model.assert_not_called()
            draft.update(title="Why does the app slow down?",visual_problem=words[0],
                         visual_mechanism=words[3],visual_response=words[7],
                         _subjects=[words[0],words[3],words[7]])
            topic=compile_episode(draft,"story","slot","Software engineering")
            validate(topic,[])
            self.assertGreaterEqual(len(topic["rules"]),count//13)

    def test_duration_policy(self):
        for duration in (36,57,92,180,234):
            self.assertEqual(episode_tempo(duration),1)
        self.assertLessEqual(260/episode_tempo(260)+4,240)
        self.assertRaises(ValueError,episode_tempo,300)
        self.assertEqual(video_format(180),"short")
        self.assertEqual(video_format(180.04),"video")
        self.assertRaises(ValueError,video_format,240.04)
        topic={"title":"Web performance #Shorts","description":"AI narration. #ScaleWithJS #Shorts\nSources"}
        self.assertEqual(apply_format(topic,240),"video")
        self.assertEqual(topic["title"],"Web performance")
        self.assertEqual(topic["description"],"AI narration. #ScaleWithJS\nSources")
        with patch.dict(os.environ,VIDEO_FORMAT="video"):
            email=receipt("public","123","ABCDEFGHIJK")
            self.assertIn(watch_url("ABCDEFGHIJK","video"),email.get_content())
            self.assertNotIn("Short",email["Subject"])

    @patch("slot_guard.subprocess.check_output")
    def test_delayed_and_backup(self,api):
        env=dict(GITHUB_EVENT_NAME="schedule",GITHUB_RUN_ID="12",GITHUB_REPOSITORY="example/repo",CRON="30 14 * * *")
        self.assertEqual(identify(datetime(2026,12,25,1,39,tzinfo=IST),env),"")
        api.assert_not_called()
        for utc,h in [(2,8),(7,13),(14,20)]:
            env["CRON"]=f"30,47 {utc} * * *"
            now=datetime(2026,12,25,h,17,tzinfo=IST)
            slot=f"2026-12-25-{h:02}"
            other=dict(id=11,head_branch="main",status="completed",event="schedule",
                       created_at=now.isoformat(),display_title="IST slot "+env["CRON"])
            api.return_value=json.dumps(dict(workflow_runs=[dict(id=12)]))
            self.assertEqual(identify(now,env),slot)
            api.return_value=json.dumps(dict(workflow_runs=[dict(id=12),other]))
            self.assertEqual(identify(now,env),"")
            other["display_title"]="IST slot 30,47 "+("2" if utc!=2 else "14")+" * * *"
            self.assertIsNone(prior_run([other],"12",slot))
