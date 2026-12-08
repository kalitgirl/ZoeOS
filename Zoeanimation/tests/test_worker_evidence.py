import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from Zoeanimation.worker_evidence import execution_identity, review_worker_evidence, workload_fingerprint


class WorkerEvidenceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        image, video = root / "image.png", root / "video.mp4"
        image.write_bytes(b"image")
        video.write_bytes(b"video")
        self.plan = SimpleNamespace(adapter_id="wan_animate_2", model_id="fixture", preset="base",
                                    prompt="private prompt", width=64, height=64, fps=24,
                                    segment_frame_length=5, num_inference_steps=1, guidance_scale=3.,
                                    reference_image=str(image), driving_video=str(video))

    def test_stable_fingerprint_changes_with_content(self):
        before = workload_fingerprint(self.plan)
        self.assertEqual(before, workload_fingerprint(self.plan))
        Path(self.plan.driving_video).write_bytes(b"changed")
        self.assertNotEqual(before, workload_fingerprint(self.plan))

    def test_settings_change_fingerprint(self):
        before = workload_fingerprint(self.plan)
        self.plan.num_inference_steps = 2
        self.assertNotEqual(before, workload_fingerprint(self.plan))

    def test_unpinned_model_cannot_become_measurement(self):
        digest = workload_fingerprint(self.plan)
        result = review_worker_evidence(self.plan, digest, digest,
                                        {"scope": "executor_wall_time_and_artifact"})
        self.assertEqual(result["status"], "needs_validation")
        self.assertIsNone(result["model_revision"])
        self.assertIsNone(result["model_measurement"])
        self.assertFalse(result["generation_ready"])
        self.assertNotIn(self.plan.prompt, json.dumps(result))
        self.assertNotIn(self.plan.reference_image, json.dumps(result))

    def test_changed_workload_and_wrong_scope(self):
        result = review_worker_evidence(self.plan, "a" * 64, "b" * 64, {"scope": "synthetic"})
        self.assertIn("workload_changed", result["reasons"])
        self.assertIn("unexpected_telemetry_scope", result["reasons"])
        self.assertIsNone(result["workload_sha256"])

    def test_observed_versions_and_frame_count_are_separate(self):
        with patch("Zoeanimation.worker_evidence.metadata.version", return_value="fixture"):
            result = execution_identity(self.plan, SimpleNamespace(), "cpu", "float32", {"decoded_frames": 8})
        self.assertEqual(result["runtime_versions"], {"torch": "fixture", "diffusers": "fixture"})
        self.assertEqual(result["decoded_frames"], 8)
        self.assertEqual(result["segment_frame_length"], 5)
        self.assertIsNone(result["model_revision"])
        self.assertEqual(result["backend_observed"], "cpu")
        self.assertNotIn(self.plan.prompt, json.dumps(result))

    def test_cuda_hip_runtime_identity(self):
        torch = SimpleNamespace(version=SimpleNamespace(hip="fixture"),
                                cuda=SimpleNamespace(current_device=lambda: 0,
                                                     get_device_name=lambda index: "fixture GPU"))
        result = execution_identity(self.plan, torch, "cuda", "float16", None)
        self.assertEqual(result["backend_observed"], "rocm")
        self.assertEqual(result["hardware_descriptors"]["device_name"], "fixture GPU")
        self.assertIsNone(result["decoded_frames"])
