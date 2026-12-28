"""Test setup-only retry bounds and safe offline package installation."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock
import subprocess
import sys
import unittest

from retry_setup import apt_install, retry, run_once


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class SetupRetryTests(unittest.TestCase):
    def simulate(self, statuses, *, attempt_seconds=10, total_seconds=60, elapsed=0):
        clock=FakeClock()
        pending=iter(statuses)
        def execute(command, seconds, label, *, privileged=False):
            clock.sleep(min(seconds,elapsed))
            return next(pending)
        calls=Mock(side_effect=execute)
        code=retry(["fake-download"],label="fixture",attempt_seconds=attempt_seconds,
                   total_seconds=total_seconds,execute=calls,clock=clock,sleep=clock.sleep)
        return code,calls,clock

    def test_first_failure_then_success(self):
        code,calls,clock=self.simulate([1,0])
        self.assertEqual(code,0)
        self.assertEqual(calls.call_count,2)
        self.assertEqual(clock.now,4)

    def test_timeout_and_failures_exhaust_three_attempts(self):
        code,calls,clock=self.simulate([124,1,124],elapsed=10)
        self.assertEqual(code,124)
        self.assertEqual(calls.call_count,3)
        self.assertEqual(clock.now,42)

    def test_budget_shrinks_final_attempt_or_stops(self):
        code,calls,clock=self.simulate([124,124,124],attempt_seconds=20,total_seconds=29,elapsed=20)
        self.assertEqual(code,124)
        self.assertEqual(calls.call_count,1)
        self.assertLessEqual(clock.now,29)
        code,calls,clock=self.simulate([124,0],attempt_seconds=20,total_seconds=35,elapsed=20)
        self.assertEqual(code,0)
        self.assertEqual(calls.call_args.args[1],6)
        self.assertLessEqual(clock.now,35)

    def test_missing_command_or_cancelled_does_not_retry(self):
        for status in (126,127,130,143):
            code,calls,_=self.simulate([status])
            self.assertEqual(code,status)
            self.assertEqual(calls.call_count,1)

    def test_invalid_or_unbounded_arguments_fail(self):
        for params in (dict(attempts=4),dict(attempts=0),dict(total_seconds=0),dict(attempt_seconds=float("inf"))):
            with self.subTest(params=params),self.assertRaises(ValueError):
                retry(["fake"],label="fixture",**params)

    def test_apt_retries_indexes_and_download_then_installs_offline_once(self):
        run=Mock(side_effect=[0,0])
        install=Mock(return_value=subprocess.CompletedProcess([],0))
        self.assertEqual(apt_install(["blender","ffmpeg"],720,clock=FakeClock(),call_retry=run,install=install),0)
        update,download=run.call_args_list
        self.assertIn("update",update.args[0])
        self.assertIn("--download-only",download.args[0])
        self.assertTrue(download.kwargs["privileged"])
        self.assertEqual(install.call_count,1)
        self.assertIn("--no-download",install.call_args.args[0])
        self.assertNotIn("--download-only",install.call_args.args[0])

    def test_exhausted_download_does_not_install_or_publish(self):
        for statuses in ([100],[0,124]):
            run=Mock(side_effect=statuses)
            install=Mock()
            self.assertNotEqual(apt_install(["blender"],720,clock=FakeClock(),call_retry=run,install=install),0)
            install.assert_not_called()

    def test_real_process_timeout_and_retry_recovery(self):
        # The fail-once subprocess creates a checkpoint to demonstrate retry
        # preserves work. This test performs no external I/O or actual uploads.
        with TemporaryDirectory() as tmp:
            marker=Path(tmp)/"checkpoint"
            command=[sys.executable,"-c",
                     "import pathlib,sys; p=pathlib.Path(sys.argv[1]); existed=p.exists(); p.touch(); sys.exit(0 if existed else 1)",
                     str(marker)]
            self.assertEqual(retry(command,label="local fail-once command",attempt_seconds=2,total_seconds=20,
                                   sleep=lambda _:None),0)
            self.assertTrue(marker.exists())
        self.assertEqual(run_once([sys.executable,"-c","import time;time.sleep(5)"],.15,"local timeout"),124)

    def test_real_timed_out_download_retries_and_recovers(self):
        with TemporaryDirectory() as tmp:
            marker=Path(tmp)/"partial-download"
            command=[sys.executable,"-c",
                     "import pathlib,sys,time; p=pathlib.Path(sys.argv[1]); existed=p.exists(); p.touch(); time.sleep(0 if existed else 10)",
                     str(marker)]
            self.assertEqual(retry(command,label="local timeout then recovery",attempt_seconds=.7,total_seconds=20,
                                   sleep=lambda _:None),0)
            self.assertTrue(marker.exists())

    def test_worker_reuses_only_verified_archives(self):
        from retry_setup import archive_digest,package_cache
        from unittest.mock import patch
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            archive=root/"blender.deb"
            archive.write_bytes(b"fixture")
            expected=archive_digest(root)
            prepare=Mock(return_value=0)
            install=Mock(return_value=subprocess.CompletedProcess([],0))
            with patch.dict("os.environ",{"RENDER_PACKAGE_CACHE":tmp,"RENDER_PACKAGE_SHA":expected}):
                self.assertEqual(apt_install(["blender"],720,call_retry=prepare,install=install),0)
            option="Dir::Cache::archives="+str(root.resolve())
            self.assertIn(option,prepare.call_args.args[0])
            self.assertIn(option,install.call_args.args[0])
            self.assertIn("--no-download",install.call_args.args[0])
            archive.write_bytes(b"changed")
            with self.assertRaises(ValueError):package_cache(root,expected)
            with self.assertRaises(ValueError):package_cache(root,"")

    def test_only_setup_is_retried_in_production_graph(self):
        attempt=Path(".github/workflows/cinematic-attempt.yml").read_text()
        parent=Path(".github/workflows/autonomous.yml").read_text()
        self.assertEqual(attempt.count("retry_setup.py apt --total-seconds 720"),3)
        self.assertIn("retry_setup.py run --label 'Qwen model download'",attempt)
        for workflow in (attempt,parent):
            self.assertIn("retry_setup.py run --label 'CPU Torch'",workflow)
            self.assertIn("timeout-minutes: 12",workflow)
        for line in (attempt+"\n"+parent).splitlines():
            if "retry_setup.py run" in line:
                self.assertNotIn("scheduled_release",line)
                self.assertNotIn("visual_recovery",line)
                self.assertNotIn("parallel_render",line)
                self.assertNotIn("notify_stage",line)
        self.assertIn("scheduled_release.py publish",parent)
        self.assertIn("vars.ZERO_SPEND_BUDGET_CONFIRMED == 'true'",parent)


if __name__=="__main__":
    unittest.main()
