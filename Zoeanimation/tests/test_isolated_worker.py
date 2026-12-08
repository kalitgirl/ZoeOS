import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import Mock, patch

from Zoeanimation import isolated_worker as worker
from Zoeanimation.adapters.wan_animate_2.request import WanAnimate2Request


@unittest.skipUnless(os.name == "posix", "POSIX guard required")
class IsolatedWorkerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        image, video = self.root / "ref.png", self.root / "drive.mp4"
        image.touch()
        video.touch()
        self.request = WanAnimate2Request(image, video, "fixture")
        self.output = self.root / "result.mp4"

    def test_consent_and_existing_output(self):
        with patch.object(worker.subprocess, "Popen") as spawn:
            with self.assertRaises(ValueError):
                worker.run_isolated(self.request, self.output)
            self.output.write_bytes(b"existing")
            with self.assertRaises(FileExistsError):
                worker.run_isolated(self.request, self.output, confirm_model_load=True)
            spawn.assert_not_called()
        self.assertEqual(self.output.read_bytes(), b"existing")

    def test_precancel_does_not_spawn(self):
        cancel = Event()
        cancel.set()
        with patch.object(worker.subprocess, "Popen") as spawn:
            result = worker.run_isolated(self.request, self.output, confirm_model_load=True, cancel=cancel)
        self.assertEqual(result["status"], "cancelled")
        spawn.assert_not_called()

    def test_success_and_failure_publish_only_success(self):
        for code in (1, 0):
            process = Mock()
            def spawn(command, **kwargs):
                work = Path(command[-2])
                self.assertEqual(kwargs["env"]["HF_HUB_OFFLINE"], "1")
                self.assertTrue(kwargs["start_new_session"])
                Path(command[-1]).write_bytes(b"fixture")
                (work / "telemetry.json").write_text(json.dumps({"scope": "executor_wall_time_and_artifact", "generation_ready": False, "artifact_bytes": 7, "artifact_sha256": hashlib.sha256(b"fixture").hexdigest()}))
                (work / "exit.json").write_text(json.dumps({"returncode": code}))
                return process
            with patch.object(worker.subprocess, "Popen", side_effect=spawn):
                result = worker.run_isolated(self.request, self.output, confirm_model_load=True)
            process.wait.assert_called_once_with(timeout=10)
            self.assertEqual(result["status"], "completed" if code == 0 else "failed")
            self.assertEqual(self.output.exists(), code == 0)

    def test_timeout_never_publishes(self):
        process = Mock()
        process.poll.return_value = None
        with patch.object(worker.subprocess, "Popen", return_value=process), patch.object(
            worker.time, "monotonic", side_effect=[0, 2]
        ):
            result = worker.run_isolated(self.request, self.output, confirm_model_load=True, timeout=1)
        self.assertEqual(result["status"], "timed_out")
        self.assertFalse(self.output.exists())
        process.wait.assert_called_once_with(timeout=10)
