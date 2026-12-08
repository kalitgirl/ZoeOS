"""Regression coverage for forced shutdown and publication failure boundaries."""
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from Zoeanimation import isolated_worker as worker
from Zoeanimation.adapters.wan_animate_2.request import WanAnimate2Request


@unittest.skipUnless(os.name == "posix", "POSIX required")
class ShutdownPublicationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        image, video = self.root / "ref.png", self.root / "drive.mp4"
        image.touch()
        video.touch()
        self.request = WanAnimate2Request(image, video, "fixture")
        self.output = self.root / "result.mp4"

    def fixture(self, *, tamper=False, forced=False, collide=False):
        process = Mock(pid=12345)
        if forced:
            process.wait.side_effect = [subprocess.TimeoutExpired("guard", 10), -9]
        def spawn(command, **kwargs):
            work, staged = Path(command[-2]), Path(command[-1])
            staged.write_bytes(b"changed" if tamper else b"fixture")
            (work / "telemetry.json").write_text(json.dumps({
                "scope": "executor_wall_time_and_artifact", "generation_ready": False,
                "artifact_bytes": 7, "artifact_sha256": hashlib.sha256(b"fixture").hexdigest(),
            }))
            (work / "exit.json").write_text(json.dumps({"returncode": 0}))
            if collide:
                self.output.write_bytes(b"existing")
            return process
        return process, spawn

    def test_forced_guard_shutdown_withholds_valid_output(self):
        process, spawn = self.fixture(forced=True)
        with patch.object(worker.subprocess, "Popen", side_effect=spawn), patch.object(
            worker.os, "killpg"
        ) as kill:
            with self.assertRaisesRegex(RuntimeError, "forced shutdown"):
                worker.run_isolated(self.request, self.output, confirm_model_load=True)
        kill.assert_called_once_with(process.pid, signal.SIGKILL)
        self.assertEqual(process.wait.call_count, 2)
        self.assertFalse(self.output.exists())
        self.assertEqual(list(self.root.glob(".zoe-animation-*")), [])

    def test_digest_mismatch_withholds_output(self):
        _, spawn = self.fixture(tamper=True)
        with patch.object(worker.subprocess, "Popen", side_effect=spawn):
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                worker.run_isolated(self.request, self.output, confirm_model_load=True)
        self.assertFalse(self.output.exists())
        self.assertEqual(list(self.root.glob(".zoe-animation-*")), [])

    def test_output_collision_during_job_is_not_overwritten(self):
        _, spawn = self.fixture(collide=True)
        with patch.object(worker.subprocess, "Popen", side_effect=spawn):
            with self.assertRaises(FileExistsError):
                worker.run_isolated(self.request, self.output, confirm_model_load=True)
        self.assertEqual(self.output.read_bytes(), b"existing")
        self.assertEqual(list(self.root.glob(".zoe-animation-*")), [])
