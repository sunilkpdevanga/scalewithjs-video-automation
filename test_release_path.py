"""Replay the scheduled artifact contract with no secrets or network."""
import hashlib
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile
from daily_publish import CHANNEL, publish, verify_source, validate, IST, datetime
from episode_generator import validate as script_hash
import test_episode_generator as fixtures
from youtube_stage import REPO, FILES, EXTRA_FILES, download, extract_review, validate_archive_names

class Contract(unittest.TestCase):
    def test_three_scheduled_artifacts(self):
        for hour in (8,14,20,11):
            with self.subTest(hour=hour),tempfile.TemporaryDirectory() as tmp:
                folder=Path(tmp)/'approved'
                slot=f'2026-12-24-{hour:02}'
                if hour==11:
                    from episode_generator import run_slot
                    slot=run_slot(datetime(2026,12,24,11,31,tzinfo=IST),dict(GITHUB_EVENT_NAME="workflow_dispatch",GITHUB_RUN_ID="42"))
                    self.assertEqual(slot,"2026-12-24-11-manual-42")
                topic=dict(fixtures.CandidateTests().candidate(),slot=slot,source_url='example')
                digest=hashlib.sha256(b'movie').hexdigest()
                review=dict(topic=topic,proof=False,sha256=digest)
                record=dict(episode=topic,slot=slot,sha256=digest,title=topic['title'],
                    description=topic['description'],source='a'*40,channel=CHANNEL,visibility='public',
                    audio_reviewed=True,visuals_reviewed=True,rights_checked=True,metadata_reviewed=True,
                    artifact_id='123')
                validate(record,datetime(2026,12,24,hour,30,tzinfo=IST))
                evidence=dict(selected=dict(source='example'),script_sha256=script_hash(topic,[]))
                z=BytesIO()
                with ZipFile(z,'w') as archive:
                    archive.writestr('review.json',json.dumps(review))
                    archive.writestr('trend-evidence.json',json.dumps(evidence))
                    archive.writestr('short.mp4',b'movie')
                    for name in FILES-{'short.mp4','review.json','direction.json'}:
                        archive.writestr(name,b'test')
                    archive.writestr('direction.json','[]')
                data=z.getvalue()
                meta=dict(expired=False,size_in_bytes=len(data),workflow_run=dict(id=42),
                    name='ScaleWithJS-HD-42-1',digest='sha256:'+hashlib.sha256(data).hexdigest())
                run=dict(id=42,head_sha='a'*40,head_branch='main',event='workflow_dispatch' if hour==11 else 'schedule',
                    head_repository=dict(full_name=REPO),path='.github/workflows/autonomous.yml',conclusion='success')
                with patch('youtube_stage.api',side_effect=[json.dumps(meta),json.dumps(run),data]), \
                     patch('youtube_stage.audit'),patch('youtube_stage.verify',return_value=digest):
                    self.assertEqual(download('123',digest,folder,scheduled=True),run)
                active=dict(run,status='in_progress',run_attempt=1,conclusion=None)
                with patch('youtube_stage.api',side_effect=[json.dumps(meta),json.dumps(active),data]), \
                     patch('youtube_stage.audit'),patch('youtube_stage.verify',return_value=digest):
                    self.assertEqual(download('123',digest,folder.parent/'active',scheduled=True,active_id='42'),active)
                with patch('youtube_stage.api',side_effect=[json.dumps(meta),json.dumps(active)]):
                    self.assertRaises(ValueError,download,'123',digest,folder,scheduled=True,active_id='43')
                with patch('episode_generator.history',return_value=[]):
                    verify_source(run,record,folder)
                    if hour==11:
                        self.assertRaises(ValueError,verify_source,dict(run,id=43),record,folder)
                        self.assertRaises(ValueError,verify_source,dict(run,event="schedule"),record,folder)
                    self.assertRaises(ValueError,verify_source,dict(run,event='pull_request'),record,folder)
                    self.assertRaises(ValueError,verify_source,run,dict(record,episode={}),folder)
                client=Mock()
                client.channel.return_value=CHANNEL
                client.already_uploaded.return_value=False
                client.upload.return_value=dict(id='ABCDEFGHIJK',snippet=dict(channelId=CHANNEL),
                                                status=dict(privacyStatus='public'))
                with patch("daily_publish.prepare_thumbnail",return_value=folder/"thumbnail.jpg"):
                    self.assertEqual(publish(folder,record,client),'ABCDEFGHIJK')
                client.already_uploaded.return_value=True
                self.assertRaises(ValueError,publish,folder,record,client)
                client.upload.assert_called_once()


class HostedArtifactContract(unittest.TestCase):
    def files(self):
        from hosted_render import sample_offsets
        shot=dict(subject="rack",first=0,stop=12,continuity_id="episode")
        world=dict(actions=[dict(frame=4,end=6)],entities=[dict(first_frame=0)])
        samples=sample_offsets([shot],world,2)
        derived=sorted(set(range(12))-set(samples))
        files={name:b"fixture" for name in FILES | {"trend-evidence.json"}}
        files.update({
            "direction.json":json.dumps([dict(shot="real_world",cuts=[dict(words=[["server",0]])])]),
            "world-plates/renderer.json":json.dumps(dict(renderer="native",visual_backend="native",
                    native=dict(profile="hosted",device="CPU",quiet_stride=2))),
            "world-plates/motion.json":json.dumps([shot]),
            "world-plates/entity-worlds.json":json.dumps({"episode":world}),
            "world-plates/semantic-audit.json":"[]",
            "semantic-master.json":"[]",
            "world-plates/native-samples-0000.json":json.dumps(dict(total_frames=12,
                native_frames=len(samples),interpolated_frames=len(derived),
                native_offsets=samples,interpolated_offsets=derived)),
        })
        return files

    def extract(self,files,folder,scheduled=True):
        data=BytesIO()
        with ZipFile(data,"w") as z:
            for name,value in files.items():
                z.writestr(name,value)
        with ZipFile(data) as z:
            extract_review(z,folder,scheduled)

    def test_hosted_cinematic_artifact_retains_and_revalidates_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)/"approved"
            files=self.files()
            self.extract(files,folder)
            self.assertEqual({str(p.relative_to(folder)) for p in folder.rglob("*") if p.is_file()},set(files))

    def test_missing_render_evidence_blocks_publication(self):
        for name in ("world-plates/renderer.json","world-plates/motion.json",
                "world-plates/entity-worlds.json","world-plates/native-samples-0000.json",
                "world-plates/semantic-audit.json","semantic-master.json"):
            with self.subTest(name=name),tempfile.TemporaryDirectory() as tmp:
                files=self.files()
                del files[name]
                with self.assertRaises((ValueError,FileNotFoundError)):
                    self.extract(files,Path(tmp)/"approved")

    def test_unexpected_path_and_tampered_samples_block_publication(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)/"approved"
            files=self.files()
            files["world-plates/../../unexpected.py"]="untrusted"
            with self.assertRaisesRegex(ValueError,"Unexpected review archive"):
                self.extract(files,folder)
            self.assertFalse(folder.exists())
            files=self.files()
            path="world-plates/native-samples-0000.json"
            report=json.loads(files[path])
            report["native_offsets"].remove(4)
            files[path]=json.dumps(report)
            with self.assertRaisesRegex(ValueError,"frame evidence"):
                self.extract(files,folder)

    def test_producer_consumer_manifest_matches_exactly(self):
        # Check the real production upload block, not an incomplete synthetic ZIP.
        # Any future added diagnostic must be deliberately allowed before release.
        import re
        workflow=Path(".github/workflows/cinematic-attempt.yml").read_text()
        block=workflow.split("id: artifact\n",1)[1].split("if-no-files-found:",1)[0]
        paths=set(re.findall(r"^\s+output/([^\s]+)\s*$",block,re.M))
        expected=FILES | EXTRA_FILES | {"trend-evidence.json","world-plates/native-samples-*.json"}
        self.assertEqual(paths,expected)
        validate_archive_names(sorted(paths-{"world-plates/native-samples-*.json"}|{"world-plates/native-samples-0000.json"}),True)

    def test_new_diagnostic_members_are_optional_and_bounded(self):
        with tempfile.TemporaryDirectory() as tmp:
            files=self.files()
            files["engagement-experiment.json"]='{"status":"insufficient_data"}'
            files["human-motion.json"]='[]'
            self.extract(files,Path(tmp)/"approved")
            self.assertTrue((Path(tmp)/"approved"/"engagement-experiment.json").exists())
            # Do not relax the trust boundary for arbitrary JSON or executables.
            for name in ("anything.json","human-motion.json.py","../engagement-experiment.json"):
                with self.subTest(name=name),self.assertRaisesRegex(ValueError,"Unexpected review archive"):
                    validate_archive_names([*files,name],True)
            with self.assertRaisesRegex(ValueError,"duplicate=True"):
                validate_archive_names([*files,"human-motion.json"],True)
            with self.assertRaisesRegex(ValueError,"Unexpected review archive"):
                validate_archive_names([*FILES,"human-motion.json"],False)

    def test_replay_only_failed_before_upload_and_successful_assembly(self):
        from handoff_validation import failed_handoff
        run=dict(path=".github/workflows/autonomous.yml",head_repository=dict(full_name=REPO),
                 head_branch="main",run_attempt=1,conclusion="failure",event="workflow_dispatch")
        render=dict(name="3. Merge, encode and audit video",conclusion="success")
        publish=dict(name="4. Public YouTube upload and email",conclusion="failure",steps=[
            dict(name="Validate audited render from this run",conclusion="failure"),
            dict(name="Publish the audited video on ScaleWithJS",conclusion="skipped")])
        self.assertEqual(failed_handoff(run,[render,publish]),publish)
        self.assertFalse(failed_handoff(dict(run,head_branch="other"),[render,publish]))
        self.assertFalse(failed_handoff(run,[dict(render,conclusion="failure"),publish]))
        self.assertFalse(failed_handoff(run,[render,dict(publish,steps=[
            dict(name="Validate audited render from this run",conclusion="success"),
            dict(name="Publish the audited video on ScaleWithJS",conclusion="failure")])]))

    def test_workflow_uploads_full_evidence_and_installs_cpu_semantic_gate(self):
        workflow=Path(".github/workflows/autonomous.yml").read_text()
        for name in ("world-plates/renderer.json","world-plates/motion.json",
                     "world-plates/entity-worlds.json","world-plates/semantic-audit.json",
                     "world-plates/native-samples-*.json","semantic-master.json"):
            self.assertIn("output/"+name,Path(".github/workflows/cinematic-attempt.yml").read_text())
        publish=workflow.split("\n  publish:",1)[1]
        self.assertIn("torch==2.6.0 --index-url https://download.pytorch.org/whl/cpu",publish)
        self.assertIn("transformers<5",publish)
        self.assertIn("python scheduled_release.py check",publish)
        self.assertIn("python -u progress_runner.py scheduled_release.py publish",publish)
