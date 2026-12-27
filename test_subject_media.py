import unittest
from unittest.mock import patch
import subject_media as sm
from world_plates import motion_plan
from episode_generator import subject_choices


def row(license="CC BY 4.0"):
    meta=dict(Artist="Author",LicenseShortName=license, LicenseUrl="https://creativecommons.org/licenses/by/4.0/")
    return dict(title="File:Wind turbine.jpg",imageinfo=[dict(
        url="https://upload.wikimedia.org/wikipedia/commons/7/77/Wind_turbine.jpg",
        mime="image/jpeg",width=3000,height=2000,size=123456,
        extmetadata={key:dict(value=value) for key,value in meta.items()})])


class SubjectLibrary(unittest.TestCase):
    def test_eligibility(self):
        self.assertIsNotNone(sm.candidate(row(),"wind turbine"))
        for lic in ("CC BY-SA 4.0","CC BY-NC 4.0","All rights reserved","GFDL"):
            self.assertIsNone(sm.candidate(row(lic),"wind turbine"))
        self.assertIsNone(sm.candidate(row(),"telescope"))
        r=row()
        r["imageinfo"][0]["url"]="https://example.org/injected.jpg"
        self.assertIsNone(sm.candidate(r,"wind turbine"))

    def test_precise_phrase(self):
        event=dict(start=0,end=6,shot="real_world",prop="power",at=0,subjects=["wind turbine","turbine"],
                   spoken=[["power",0],["wind",1.6],["turbine",2],["battery",4]])
        plan=list(motion_plan([event]))
        self.assertEqual([(s["subject"],s["first"]) for s in plan],
                         [("power",0),("media:wind turbine",39),("power",96)])

    @patch("episode_generator.model_json")
    def test_only_terms_from_reports(self, model):
        model.return_value={"subjects":["elephant","unknown","https://url","wind turbine","phone"]}
        self.assertEqual(subject_choices([dict(title="Elephant passes wind turbine and phone")],1),
                         ["elephant","wind turbine"])

    @patch("subject_media.resolve",side_effect=ValueError("No eligible visual"))
    def test_missing_subject_blocks(self,resolve):
        self.assertRaises(ValueError,sm.prepare,[dict(subject="media:elephant")],None)

    def test_tracking_and_audit(self):
        item=row()
        item["imageinfo"][0]["url"]+="?utm_source=en.wikipedia.org"
        record=sm.candidate(item,"wind turbine")
        self.assertNotIn("?",record["url"])
        events=[dict(cuts=[dict(subject="media:wind turbine")])]
        records={"media:wind turbine":dict(record,term="wind turbine",sha256="a"*64,score=25)}
        topic=dict(visual_sources=records,description=sm.attribution(records))
        sm.audit_sources(topic,events)
        self.assertRaises(ValueError,sm.audit_sources,dict(topic,description=""),events)
        self.assertRaises(ValueError,sm.audit_sources,{},events)

    @patch("subject_media.read",return_value=b'{}')
    def test_category_fallback(self,read):
        sm.query("volcano","category")
        self.assertIn("Category%3AVolcanoes",read.call_args.args[0])
        item=row()
        item["title"]="File:Volcanoes in Hawaii.jpg"
        self.assertIsNotNone(sm.candidate(item,"volcano"))

    def test_narration_to_cuts(self):
        from director import timeline
        from episode_generator import KEYS,compile_episode,label_spoken_props,validate
        terms=["wind turbine","telescope","elephant"]
        data=dict(title="Field observations",_subjects=terms)
        for i,key in enumerate(KEYS):
            name=terms[0 if i<3 else 1 if i<7 else 2]
            data[key]=f"{key} shows the {name} from another angle in the valley"
        episode=compile_episode(label_spoken_props(data),"story","2026-12-24-13","Field observations")
        validate(episode,[])
        for interval in (.25,.45):
            words=" ".join(data[key] for key in KEYS).split()
            end=interval*len(words)
            cues=[(0,end,[(i*interval,(i+1)*interval,w) for i,w in enumerate(words)])]
            cuts=list(motion_plan(timeline(cues,end,episode["rules"])))
            self.assertEqual({s["subject"] for s in cuts},{"media:"+t for t in terms})
            self.assertEqual(cuts[-1]["stop"],sm.math.ceil(24*end))


class LocalTechnologyTests(unittest.TestCase):
    @patch("subject_media._search_resume",0)
    @patch("subject_media.time.monotonic")
    @patch("subject_media.read")
    def test_busy_only_pauses_full_text(self,read,clock):
        clock.return_value=200
        read.side_effect=[b'{"error":{"code":"cirrussearch-too-busy-error"}}',b'{}',b'{}',b'{}']
        sm.query("unknown","video")
        sm.query("unknown","bitmap")
        sm.query("another","video")
        self.assertEqual(read.call_count,1)
        sm.query("another","article")
        sm.query("another","category")
        self.assertEqual(read.call_count,3)
        clock.return_value=321
        sm.query("another","video")
        self.assertEqual(read.call_count,4)

    @patch("subject_media.resolve",side_effect=AssertionError("unexpected network"))
    def test_failed_subjects_render_offline(self,resolve):
        import shutil
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from world_plates import render_world_clip
        terms=["attackers","internal camera feed","advisors","smart glasses","server rack","digital tools","ai models","ios beta update","smartphone","tablet","laptop","processor","database","router"]
        events=[dict(shot="real_world",start=i/2,end=(i+1)/2,at=i/2,
                     spoken=[(w,i/2+j*.1) for j,w in enumerate(term.split())],
                     subjects=[term],prop="media:"+term) for i,term in enumerate(terms)]
        plan=list(motion_plan(events))
        self.assertEqual([s["illustrates"] for s in plan],terms)
        self.assertEqual([s["subject"] for s in plan],["intrusion","optics","advisor","wearable","rack","workspace","inference","update","handset","tablet","notebook","silicon","storage","network"])
        self.assertEqual(sm.prepare(plan,None),{})
        self.assertEqual(list(motion_plan([dict(e,subjects=[]) for e in events])),plan)
        if shutil.which("blender") and shutil.which("ffmpeg"):
            with TemporaryDirectory() as folder:
                render_world_clip(Path(folder),events,renderer="legacy")

    def test_replacement_reads_channel_only(self):
        from pathlib import Path
        workflow=(Path(__file__).parent/".github/workflows/cinematic-attempt.yml").read_text()
        # Verify the actual preparation contract, not whether the environment
        # is assigned inline on one particular shell command.
        start=workflow.index("      - name: Prepare single narrated timeline")
        stop=workflow.index("      - name: Bind failed preflight",start)
        plan=workflow[start:stop]
        export=plan.index("export CHANNEL_UPLOADS=channel-uploads.json")
        for command in ("progress_runner.py director.py --topic candidate.json --prepare-only",
                        "progress_runner.py preflight_reserve.py"):
            self.assertLess(export,plan.index(command))
        self.assertNotIn("actions/cache", workflow)
        prepare_upload=workflow.index("uses: actions/upload-artifact",stop)
        self.assertLess(render,prepare_upload)
        finish=workflow.index('python -u progress_runner.py parallel_render.py finish --count "${{ needs.prepare.outputs.worker_count }}"')
        upload=workflow.index("uses: actions/upload-artifact",finish)
        self.assertIn("steps.render.outputs.sha256 != ''",workflow[upload:upload+180])
        self.assertLess(prepare_upload,finish)
        self.assertIn("if: steps.artifact.outputs.artifact-id != ''",workflow)


    def test_transfer_cues_and_camera_continuity(self):
        from tech_scenes import action_clock
        event=dict(first=0,stop=48,words=[("database",0),("writes",1)])
        self.assertEqual(action_clock(event,.9,24),(0,-1))
        self.assertEqual(action_clock(dict(event,words=[("reads",1)]),47/24,24),(1,1))
        events=[dict(shot="real_world",prop="phone",spoken=[("processor",i)],start=i,end=i+1,at=i) for i in range(2)]
        a,b=motion_plan(events)
        self.assertEqual(b["camera_start"],a["first"])

    def test_local_story_without_model_extraction(self):
        from episode_generator import KEYS,label_spoken_props,story_props
        data={k:"The "+("smartphone" if i<3 else "router" if i<7 else "database")+" processes the request." for i,k in enumerate(KEYS)}
        self.assertEqual([p for _,p in story_props(label_spoken_props(data))],
                         ["media:smartphone","media:router","media:database"])
