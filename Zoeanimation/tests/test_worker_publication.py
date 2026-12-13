import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from time import monotonic, sleep
import unittest

from Zoeanimation.worker_publication import verify_staged_artifact
from Zoeanimation import isolated_worker as worker


@unittest.skipUnless(os.name == "posix", "POSIX required")
class PublicationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.staged = self.root / "output.mp4"
        self.staged.write_bytes(b"fixture")
        self.report = {"scope": "executor_wall_time_and_artifact", "generation_ready": False,
                       "artifact_bytes": 7, "artifact_sha256": hashlib.sha256(b"fixture").hexdigest()}

    def test_valid(self):
        verify_staged_artifact(self.staged, self.report)

    def test_same_size_mutation(self):
        self.staged.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            verify_staged_artifact(self.staged, self.report)

    def test_missing_or_invalid_telemetry(self):
        for report in ({}, dict(self.report, artifact_bytes=True),
                       dict(self.report, generation_ready=True), dict(self.report, artifact_sha256="x")):
            with self.assertRaises(ValueError):
                verify_staged_artifact(self.staged, report)

    def test_symlink_rejected(self):
        other = self.root / "other"
        self.staged.rename(other)
        self.staged.symlink_to(other)
        with self.assertRaises(OSError):
            verify_staged_artifact(self.staged, self.report)

    def test_parent_death_stops_descendant(self):
        heartbeat = self.root / "heartbeat"
        child_code = "import sys,time; p=open(sys.argv[1],'ab',buffering=0);\nwhile True:\n p.write(b'x'); time.sleep(.02)"
        parent_code = """
import os, subprocess, sys, time
from pathlib import Path
guard, root, heartbeat, child_code = sys.argv[1:]
r,w = os.pipe()
wrapper = 'import subprocess,sys,time; subprocess.Popen(sys.argv[1:]); time.sleep(120)'
p = subprocess.Popen([sys.executable, '-u', guard, '--guard', str(r),
    str(Path(root)/'exit.json'), '--', sys.executable, '-c', wrapper,
    sys.executable, '-c', child_code, heartbeat], pass_fds=(r,), start_new_session=True,
    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
os.close(r)
time.sleep(120)
"""
        parent = subprocess.Popen([sys.executable, "-c", parent_code,
            str(worker.ROOT / "Zoeanimation/backend_manager.py"), str(self.root),
            str(heartbeat), child_code])
        try:
            deadline = monotonic() + 10
            while not heartbeat.exists() and monotonic() < deadline:
                sleep(.02)
            self.assertTrue(heartbeat.exists())
            parent.kill()
            parent.wait(timeout=5)
            sleep(.5)
            size = heartbeat.stat().st_size
            sleep(.3)
            self.assertEqual(heartbeat.stat().st_size, size)
        finally:
            if parent.poll() is None:
                parent.kill()
                parent.wait(timeout=5)
