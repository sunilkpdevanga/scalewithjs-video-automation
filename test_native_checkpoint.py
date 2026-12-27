"""No-network tests for bounded, integrity-checked native frame recovery."""
import json
from pathlib import Path
import signal
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock
from PIL import Image
from native_checkpoint import FrameCheckpoint,run_native_group


class NativeCheckpointTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder=Path(self.tmp.name)
        self.track=dict(shots=[dict(first=0,stop=3)],native_render=dict(checkpoint=True,
            directory=str(self.folder),sample_indices=[0,1,2],width=16,height=32))

    def pixel(self,index,size=(16,32),color="red"):
        path=self.folder/f"frame-{index:06d}.png"
        Image.new("RGB",size,color).save(path)
        return path

    def test_reuse_only_completed_unchanged_frames(self):
        a=FrameCheckpoint(self.track)
        self.assertEqual(a.start(),set())
        verified=self.pixel(0)
        a.commit(0)
        self.pixel(1);a.commit(1)
        self.pixel(1,color="blue") # altered after committed
        self.pixel(2) # process interrupted before commit
        b=FrameCheckpoint(self.track)
        self.assertEqual(b.start(),{0})
        self.assertTrue(verified.exists())
        self.assertFalse(b.frame_path(1).exists())
        self.assertFalse(b.frame_path(2).exists())
        for i in (1,2):
            self.pixel(i);b.commit(i)
        self.assertEqual(b.complete(),dict(attempts=2,reused_frames=1,native_frames=3))
        with self.assertRaisesRegex(ValueError,"exhausted"):FrameCheckpoint(self.track).start()

    def test_wrong_track_or_assignment_is_not_reusable(self):
        a=FrameCheckpoint(self.track);a.start()
        self.pixel(0);a.commit(0)
        for modified in (dict(self.track,shots=[dict(first=1,stop=4)]),
                         dict(self.track,native_render=dict(self.track["native_render"],sample_indices=[1,2]))):
            with self.assertRaisesRegex(ValueError,"inconsistent"):FrameCheckpoint(modified)
        self.assertTrue(a.frame_path(0).is_file())

    def test_wrong_dimensions_and_truncated_frame_rejected(self):
        a=FrameCheckpoint(self.track);a.start()
        self.pixel(0,size=(32,16))
        with self.assertRaisesRegex(ValueError,"dimensions"):a.commit(0)
        path=self.pixel(0);path.write_bytes(path.read_bytes()[:-5])
        with self.assertRaisesRegex(ValueError,"Incomplete"):a.commit(0)
        with self.assertRaisesRegex(ValueError,"incomplete"):a.complete()
        with self.assertRaisesRegex(ValueError,"Unexpected"):a.commit(4)

    def test_malformed_ledger_rejected_not_silently_reused(self):
        a=FrameCheckpoint(self.track);a.start()
        ledger=json.loads(a.path.read_text())
        ledger["frames"]["999"]="a"*64;a.path.write_text(json.dumps(ledger))
        with self.assertRaisesRegex(ValueError,"unassigned"):FrameCheckpoint(self.track)

    def test_retry_only_process_crashes_once_with_one_deadline(self):
        crash=subprocess.CalledProcessError(-signal.SIGSEGV,["blender"])
        succeed=subprocess.CompletedProcess(["blender"],0)
        run=Mock(side_effect=[crash,succeed])
        clock=Mock(side_effect=[0.,10.,11.])
        self.assertEqual(run_native_group(["blender"],100.,run=run,clock=clock),2)
        self.assertEqual([x.kwargs["timeout"] for x in run.call_args_list],[100.,89.])
        run=Mock(side_effect=crash)
        with self.assertRaises(subprocess.CalledProcessError):run_native_group(["blender"],100.,run=run,clock=lambda:0.)
        self.assertEqual(run.call_count,2)
        for err in (subprocess.CalledProcessError(1,["blender"]),
                    subprocess.CalledProcessError(-signal.SIGTERM,["blender"]),
                    subprocess.TimeoutExpired(["blender"],40)):
            run=Mock(side_effect=err)
            with self.assertRaises(type(err)):run_native_group(["blender"],100.,run=run,clock=lambda:0.)
            self.assertEqual(run.call_count,1)
        run=Mock(side_effect=crash)
        with self.assertRaises(subprocess.CalledProcessError):run_native_group(["blender"],59.,run=run,clock=lambda:0.)
        self.assertEqual(run.call_count,1)

if __name__=="__main__":unittest.main()
