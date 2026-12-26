import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import wave
import shutil
from unittest.mock import patch
import numpy as np
from narration_clock import build,verify,RATE
from world_plates import native_settings
from hosted_render import expand_sequence
from PIL import Image

@unittest.skipUnless(shutil.which("ffmpeg"),"Requires FFmpeg")
class DecodedNarrationClock(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.out=Path(self.tmp.name)
        rng=np.random.default_rng(43);t=np.arange(48000*3)/48000
        # Speech-like changing deterministic waveform; actual AAC encode and
        # decode are exercised. This does not pretend to be real words.
        voice=.08*np.sin(2*np.pi*(218*t+19*t*t))+.05*np.sin(2*np.pi*(477*t+33*t*t))
        voice+=.04*rng.normal(size=len(t));voice*=.7+.25*np.sin(t*7)
        with wave.open(str(self.out/"voice.wav"),"wb") as w:
            w.setparams((1,2,48000,0,"NONE",""));w.writeframes((voice*32767).astype("<i2").tobytes())
        self.events=[dict(scene_id="scene-001",start=0,end=1.5,spoken=[["battery",.10],["charges",.72]],
                         adaptive_actions=[dict(word="charges",at=.72)]),
                     dict(scene_id="scene-002",start=1.5,end=3,spoken=[["motor",1.62],["rotates",2.32]],
                         adaptive_actions=[dict(word="rotates",at=2.32)])]
        self.cues=[(e["start"],e["end"],[(t,t+.12,w) for w,t in e["spoken"]]) for e in self.events]
        build(self.out,self.events,self.cues)
    def encode(self,filters="anull"):
        output=self.out/"short.mp4"
        subprocess.run(["ffmpeg","-y","-v","error","-i",str(self.out/"voice.wav"),"-af",filters,"-c:a","aac","-b:a","96k",str(output)],check=True)
    def test_actual_encoded_narration_accepted(self):
        self.encode()
        report=verify(self.out,self.events)
        self.assertTrue(report["passed"])
        self.assertEqual(report["checked_anchors"],6)
        self.assertLess(report["max_abs_offset_ms"],20)
        # Release job has the evidence and the encoded master, not source WAV.
        (self.out/"voice.wav").unlink()
        self.assertTrue(verify(self.out,self.events)["passed"])
    def test_same_duration_shifted_audio_rejected(self):
        self.encode("adelay=170,atrim=end=3")
        with self.assertRaisesRegex(ValueError,"Decoded narration mismatch"):verify(self.out,self.events)
    def test_same_duration_unrelated_audio_rejected(self):
        self.encode("volume=0")
        with self.assertRaisesRegex(ValueError,"Decoded narration mismatch"):verify(self.out,self.events)
    def test_caption_timestamps_cannot_shift(self):
        from render import clock
        self.encode()
        p=self.out/"captions.srt"
        p.write_text("1\n00:00:00,000 --> 00:00:01,500\nbattery charges\n\n2\n00:00:01,500 --> 00:00:03,000\nmotor rotates\n")
        self.assertTrue(verify(self.out,self.events)["passed"])
        p.write_text(p.read_text().replace("00:00:01,500","00:00:01,700"))
        with self.assertRaisesRegex(ValueError,"caption"):verify(self.out,self.events)
    def test_missing_action_anchor_rejected(self):
        self.encode()
        p=self.out/"narration-clock.json";r=json.loads(p.read_text());r["anchors"].pop();p.write_text(json.dumps(r))
        with self.assertRaisesRegex(ValueError,"inconsistent"):verify(self.out,self.events)
    def test_missing_spoken_word_rejected(self):
        self.events[0]["spoken"].pop()
        with self.assertRaisesRegex(ValueError,"differ"):build(self.out,self.events,self.cues)

class NativeHD(unittest.TestCase):
    def test_hosted_rejects_downscale_and_low_sample(self):
        for extra in ({"SCALEWORLD_NATIVE_WIDTH":"540"},{"SCALEWORLD_NATIVE_SAMPLES":"4"},
                      {"SCALEWORLD_NATIVE_ENGINE":"CYCLES","SCALEWORLD_CYCLES_DENOISE":"0"}):
            with self.subTest(extra=extra),patch.dict("os.environ",{"SCALEWORLD_RENDER_PROFILE":"hosted",**extra},clear=True):
                with self.assertRaisesRegex(ValueError,"native 1080"):native_settings()
    def test_diagnostic_override_is_disabled_in_actions(self):
        with patch.dict("os.environ",{"SCALEWORLD_RENDER_PROFILE":"hosted","SCALEWORLD_NATIVE_WIDTH":"180",
             "SCALEWORLD_LOCAL_DIAGNOSTIC":"1","GITHUB_ACTIONS":"true"},clear=True):
            with self.assertRaises(ValueError):native_settings()
    def test_worker_projection_fails_early_without_quality_downgrade(self):
        from hosted_render import check_projection
        self.assertIsNone(check_projection([100,10,10],900,10))
        self.assertEqual(check_projection([100,3,4,5],20,100),80)
        with self.assertRaisesRegex(RuntimeError,"worker budget"):
            check_projection([100,24,25,26],400,1000)
    def test_exact_native_dimensions_and_inventory(self):
        with TemporaryDirectory() as d:
            root=Path(d);shots=[dict(first=0,stop=3)];world=dict(actions=[],entities=[])
            for i in range(3):Image.new("RGB",(1080,1920),(i,50,90)).save(root/f"frame-{i:06d}.png")
            report=expand_sequence(root,shots,world,1,root/"report.json",size=(1080,1920))
            self.assertEqual(report["interpolated_frames"],0)
            self.assertEqual(report["native_size"],[1080,1920])
            Image.new("RGB",(540,960)).save(root/"frame-000001.png")
            with self.assertRaisesRegex(ValueError,"dimensions"):expand_sequence(root,shots,world,1,root/"report.json",size=(1080,1920))
    @unittest.skipUnless(shutil.which("ffmpeg"),"Requires FFmpeg")
    def test_tempo_remaps_every_phrase_boundary(self):
        from render import tempo_aligned
        t=np.arange(24000)/24000;audio=(.1*np.sin(2*np.pi*(220*t+20*t*t))).astype("float32")
        parts,cues,edges=tempo_aligned([audio,audio],[(0,24000,[(2000,10000,"one")]),(24000,48000,[(26000,34000,"two")])],[0,24000,48000],1.1)
        self.assertEqual(edges,[0,len(parts[0]),len(parts[0])+len(parts[1])])
        self.assertEqual(cues[1][0],edges[1])
        self.assertGreater(cues[1][2][0][0],edges[1])
        self.assertLess(cues[1][2][0][1],edges[2])

if __name__=="__main__":unittest.main()
