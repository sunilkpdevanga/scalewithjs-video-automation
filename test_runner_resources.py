"""Runner sizing, artifact minimization and actual direct HD encode."""
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from runner_resources import available_cores,cpu_threads,pipeline_threads,github_environment
from parallel_render import pack_worker_input,digest


class RunnerTests(unittest.TestCase):
    def test_public_and_private_actual_allocation(self):
        for visible,quota,expected in [(4,"max 100000",4),(2,"max 100000",2),(8,"200000 100000",2),(8,"100000 100000",1)]:
            with patch.dict(os.environ,{"GITHUB_ACTIONS":"true"}),patch("os.sched_getaffinity",return_value=set(range(visible))),patch("pathlib.Path.read_text",return_value=quota):
                self.assertEqual(available_cores(),expected)
                self.assertEqual(cpu_threads(),expected)
                self.assertEqual(set(github_environment().values()),{str(expected)})
                dec,enc=pipeline_threads()
                self.assertLessEqual(dec+enc,max(2,expected))
        with patch.dict(os.environ,{"GITHUB_ACTIONS":"false"}),patch("os.sched_getaffinity",return_value=set(range(12))),patch("pathlib.Path.read_text",side_effect=FileNotFoundError):
            self.assertEqual(cpu_threads(),2)

    def test_pack_only_required_inputs_and_preserve_binding(self):
        with TemporaryDirectory() as temp:
            root=Path(temp);src=root/"out";src.mkdir();dst=root/"worker";folder=src/"world-plates";folder.mkdir()
            path=folder/"assembly.bin";path.write_bytes(b"verified native asset")
            state=src/"prepared-state.json"
            state.write_text(json.dumps(dict(events=[],records={"x":dict(file=path.name,sha256=digest(path))})))
            (src/"closing.wav").write_bytes(b"a"*10000)
            (folder/"preview.png").write_bytes(b"preview")
            size=pack_worker_input(src,dst)
            self.assertEqual({str(p.relative_to(dst)) for p in dst.rglob("*") if p.is_file()},{"prepared-state.json","world-plates/assembly.bin"})
            self.assertEqual(digest(state),digest(dst/state.name))
            self.assertEqual(digest(path),digest(dst/"world-plates"/path.name))
            self.assertEqual(size,state.stat().st_size+path.stat().st_size)
            self.assertLess(size,10000)

    def test_pack_rejects_tamper_traversal_and_symlink(self):
        with TemporaryDirectory() as temp:
            root=Path(temp);src=root/"out";src.mkdir();folder=src/"world-plates";folder.mkdir()
            secret=root/"secret";secret.write_bytes(b"secret")
            (folder/"link.bin").symlink_to(secret)
            (folder/"bad.bin").write_bytes(b"different")
            for file,sha in [("../secret",digest(secret)),("link.bin",digest(secret)),("bad.bin",digest(secret))]:
                (src/"prepared-state.json").write_text(json.dumps(dict(records={"x":dict(file=file,sha256=sha)})))
                dst=root/"worker"
                with self.assertRaises(ValueError):pack_worker_input(src,dst)
                self.assertFalse(dst.exists())

    def test_workflow_keeps_assembler_full_and_workers_thin(self):
        workflow=Path(".github/workflows/cinematic-attempt.yml").read_text()
        _,rest=workflow.split("\n  world:\n")
        world,assembly=rest.split("\n  generate:\n")
        self.assertIn("name: native-input-",world)
        self.assertNotIn("name: prepared-",world)
        self.assertIn("name: prepared-",assembly)
        self.assertEqual(workflow.count("python runner_resources.py | tee"),3)
        self.assertIn('native-input-$ATTEMPT_MODE-$GITHUB_RUN_ID',assembly)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"Requires FFmpeg")
class EncodeTests(unittest.TestCase):
    def test_direct_world_preserves_frame_count_audio_and_sample_order(self):
        from director import edit
        from rendered_semantics import extract_frames
        with TemporaryDirectory() as temp:
            out=Path(temp)
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=size=1080x1920:rate=24:duration=0.5",
                "-an","-c:v","libx264","-threads","2","-preset","ultrafast",str(out/"real-world.mp4")],check=True)
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","sine=frequency=400:sample_rate=48000:duration=0.75",str(out/"mix.wav")],check=True)
            (out/"master.ass").write_text("[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\nStyle: Default,DejaVu Sans,54,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,2,0,2,10,10,10,1\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\nDialogue: 0,0:00:00.00,0:00:00.50,Default,,0,0,0,,Test caption\n")
            edit(out,["real_world"]*12,{})
            streams=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-of","json",out/"short.mp4"]))["streams"]
            self.assertEqual([(s["codec_type"],s["codec_name"]) for s in streams],[("video","h264"),("audio","aac")])
            self.assertEqual(int(streams[0]["nb_frames"]),12)
            self.assertEqual((streams[0]["width"],streams[0]["height"]),(1080,1920))
            self.assertAlmostEqual(float(streams[1]["duration"]),0.75,delta=.06)
            samples=extract_frames(out/"short.mp4",[5,0,5,11])
            self.assertEqual(list(samples),[0,5,11])
            self.assertTrue(all(im.size==(224,398) for im in samples.values()))
            self.assertNotEqual(samples[0].tobytes(),samples[11].tobytes())
            with self.assertRaisesRegex(ValueError,"Incomplete world stream"):
                edit(out,["real_world"]*11,{})
