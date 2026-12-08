"""Exercise real POSIX guard/worker lifecycle with a harmless substitute child."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from threading import Event, Thread
from time import monotonic, sleep
from unittest.mock import patch

from Zoeanimation import isolated_worker as worker
from Zoeanimation.adapters.wan_animate_2.request import WanAnimate2Request


@unittest.skipUnless(os.name == "posix", "POSIX guard required")
class WorkerProcessLifecycleTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        image, video = self.root / "ref.png", self.root / "drive.mp4"
        image.touch()
        video.touch()
        self.request = WanAnimate2Request(image, video, "fixture")
        self.output = self.root / "result.mp4"
        self.heartbeat = self.root / "heartbeat"
        self.processes = []

    def run_fixture(self, mode, **kwargs):
        real_popen = subprocess.Popen
        def spawn(command, **options):
            # Preserve the actual guard, inherited pipe, session and process.
            # Replace only the downstream model child, never load Torch.
            work, staged = command[-2:]
            code = """
import hashlib, json, sys, time
from pathlib import Path
work, staged, heartbeat = map(Path, sys.argv[1:4])
mode = sys.argv[4]
staged.write_bytes(b'fixture')
(work / 'telemetry.json').write_text(json.dumps({'scope': 'executor_wall_time_and_artifact', 'generation_ready': False, 'artifact_bytes': 7, 'artifact_sha256': hashlib.sha256(b'fixture').hexdigest()}))
if mode == 'fail':
    raise SystemExit(7)
if mode == 'wait':
    while True:
        with heartbeat.open('ab') as stream:
            stream.write(b'x')
        time.sleep(.02)
"""
            separator = command.index("--")
            proc = real_popen(command[:separator + 1] + [
                sys.executable, "-c", code, work, staged, str(self.heartbeat), mode
            ], **options)
            self.processes.append(proc)
            if mode == "wait" and kwargs.get("cancel") is None:
                # Start the timeout measurement only after the fixture is active.
                deadline = monotonic() + 10
                while not self.heartbeat.exists() and proc.poll() is None and monotonic() < deadline:
                    sleep(.02)
            return proc
        with patch.object(worker.subprocess, "Popen", side_effect=spawn):
            result = worker.run_isolated(self.request, self.output, confirm_model_load=True, **kwargs)
        self.assertTrue(all(p.poll() is not None for p in self.processes))
        self.assertEqual(list(self.root.glob(".zoe-animation-*")), [])
        return result

    def test_completed_child(self):
        report = self.run_fixture("success", timeout=10)
        self.assertEqual(report["status"], "completed")
        self.assertEqual(self.output.read_bytes(), b"fixture")

    def test_failed_child_and_retry(self):
        report = self.run_fixture("fail", timeout=10)
        self.assertEqual(report["status"], "failed")
        self.assertFalse(self.output.exists())
        self.assertEqual(self.run_fixture("success", timeout=10)["status"], "completed")

    def test_timeout(self):
        report = self.run_fixture("wait", timeout=1)
        self.assertEqual(report["status"], "timed_out")
        self.assertFalse(self.output.exists())
        self.assert_stopped_heartbeat()

    def assert_stopped_heartbeat(self):
        self.assertTrue(self.heartbeat.exists(), "fixture did not start")
        before = self.heartbeat.stat().st_size
        sleep(.2)
        self.assertEqual(self.heartbeat.stat().st_size, before)

    def test_cancel_active_child(self):
        cancel = Event()
        def request_cancel():
            deadline = monotonic() + 5
            while not self.heartbeat.exists() and monotonic() < deadline:
                sleep(.02)
            cancel.set()
        thread = Thread(target=request_cancel, daemon=True)
        thread.start()
        try:
            report = self.run_fixture("wait", timeout=10, cancel=cancel)
        finally:
            thread.join(timeout=6)
        self.assertEqual(report["status"], "cancelled")
        self.assertFalse(self.output.exists())
        self.assert_stopped_heartbeat()
