"""Offline integration tests: fake local model, actual FFmpeg decoding/encoding."""
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from shutil import copyfile

from video_ai import Budget, Session, Wan, decorate, route, verify_manifest, payload, generation_frames
from rendered_semantics import action_samples


def shot(subject, first, stop, words, actions=()):
    return dict(subject=subject,first=first,stop=stop,words=[[w,first/24+i*.1]
                for i,w in enumerate(words.split())],actions=list(actions),continuity_id="sample")


class FakeModel:
    provenance=dict(model="Wan-AI/Wan2.2-TI2V-5B",code_revision="test-fixture")
    def __init__(self, source):
        self.source=source
        self.calls=[]
    def generate(self, body, path, *, reference=None):
        self.calls.append((body,reference))
        copyfile(self.source,path)


class VideoAITests(unittest.TestCase):
    def test_route_keeps_word_actions_and_continuation_native(self):
        plan=[shot("rack",0,48,"Modern server racks inside a data center"),
              shot("handset",48,96,"A phone sends data toward the server",[dict(at=3.9,kind="send")]),
              shot("rack",96,144,"Beautiful data center infrastructure"),
              shot("silicon",144,192,"A microprocessor inside an electronic circuit"),
              shot("legal",192,240,"Court document about an official ruling"),
              shot("network",240,288,"Ten seconds of network latency")]
        rows=decorate(plan,24)
        self.assertEqual([r["backend"] for r in rows],["wan","native","native","wan","native","native"])
        self.assertEqual(rows[1]["reason"],"word-action-or-continuity")
        self.assertEqual(rows[2]["reason"],"word-action-or-continuity")
        self.assertEqual(payload(rows[0])["width"],704)
        self.assertEqual(generation_frames(5),121)
        self.assertIn("Modern server racks",rows[0]["prompt"])
        self.assertEqual(plan[0]["visual_backend"],"wan")
        self.assertEqual(len(action_samples(plan[0],0,24)),3)
        self.assertNotIn("visual_backend",plan[1])

    def test_explicit_gpu_work_limits_and_missing_runtime(self):
        with patch.dict(os.environ,{},clear=True):
            with self.assertRaisesRegex(ValueError,"explicit"): Budget.configured()
            with self.assertRaisesRegex(ValueError,"checkpoint"): Wan()
        with patch.dict(os.environ,{"SCALEWORLD_AI_MAX_SECONDS":"5","SCALEWORLD_AI_MAX_JOBS":"2"},clear=True):
            self.assertEqual(Budget.configured(),Budget(5,2))
        rows=route([shot("rack",0,72,"A row of modern server racks")],24)
        self.assertEqual(Budget(3,1).check(rows),3)
        with self.assertRaisesRegex(ValueError,"budget"): Budget(2,1).check(rows)
        with self.assertRaisesRegex(ValueError,"no eligible"): Budget(3,1).check([])

    def test_network_traffic_never_switches_to_road(self):
        from documentary import subject
        words=[[w,i*.1] for i,w in enumerate("households access the service during heavy traffic".split())]
        self.assertEqual(subject(words,len(words)-1),"network")
        road=[[w,i*.1] for i,w in enumerate("cars move through road traffic".split())]
        self.assertIsNone(subject(road,len(road)-1))  # standard road resolver remains responsible

    def test_real_ffmpeg_normalization_reference_and_resume(self):
        with TemporaryDirectory() as root:
            root=Path(root)
            source=root/"fixture.mp4"
            # Local test pattern, NOT an AI-generated clip.
            subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i",
                "testsrc2=size=360x640:rate=24:duration=2","-an","-c:v","libx264","-threads","1",source],check=True)
            shots=[shot("rack",0,42,"A professional server room with racks"),
                   shot("rack",42,84,"A data center with parallel server rows")]
            rows=decorate(shots,24)
            fake=FakeModel(source)
            session=Session(root/"generated",rows,24,transport=fake,budget=Budget(4,2))
            clip=session.render(rows[0]);session.render(rows[1]);session.finish()
            self.assertTrue(clip.exists())
            doc=verify_manifest(root/"generated",shots)
            self.assertEqual(doc["clips"][0]["frame_count"],42)
            self.assertTrue(doc["clips"][1]["reference_sha256"])
            self.assertEqual(len(fake.calls),2)
            self.assertIsNone(fake.calls[0][1])
            self.assertTrue(fake.calls[1][1].is_file())
            retry=FakeModel(source)
            resumed=Session(root/"generated",rows,24,transport=retry,budget=Budget(4,2))
            resumed.render(rows[0]);resumed.render(rows[1]);resumed.finish()
            self.assertEqual(retry.calls,[])
            with self.assertRaisesRegex(ValueError,"different plan"):
                Session(root/"generated",rows,24,transport=retry,budget=Budget(5,2))
            clip.write_bytes(b"changed")
            with self.assertRaises(ValueError): verify_manifest(root/"generated",shots)

    def test_all_100_scripts_route_without_violating_action_onsets(self):
        from regression_100 import build_case,full_events
        from world_plates import motion_plan
        for i in range(100):
            plan=list(motion_plan(list(full_events([build_case(i)])),24))
            rows=route(plan,24)
            self.assertTrue(any(r["backend"]=="wan" for r in rows),i)
            for cut,row in zip(plan,rows):
                if cut.get("actions"): self.assertEqual(row["backend"],"native")


if __name__=="__main__":
    unittest.main()
