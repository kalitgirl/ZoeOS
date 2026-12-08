"""Executor telemetry ordering tests with synthetic output and mocked runtime."""
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from Zoeanimation.adapters.wan_animate_2 import executor
from Zoeanimation.adapters.wan_animate_2.request import MODEL_IDS


class ExecutorTelemetryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name).resolve() / "result.mp4"
        self.plan = SimpleNamespace(generation_ready=False, state_modified=False,
                                    adapter_id="wan_animate_2", preset="base", model_id=MODEL_IDS["base"],
                                    reference_image="fixture.png", driving_video="fixture.mp4", prompt="fixture",
                                    width=64, height=64, fps=24, segment_frame_length=5, num_inference_steps=1)
        self.pipeline = MagicMock(return_value=SimpleNamespace(videos=[["frame"]]))
        self.factory = MagicMock(return_value=self.pipeline)
        utils = SimpleNamespace(load_image=lambda path: None, load_video=lambda *args, **kwargs: ([], 24),
                                export_to_video=lambda frames, path, fps: Path(path).write_bytes(b"fixture"))
        runtime = patch.dict(sys.modules, {"torch": SimpleNamespace(float32="fp32", float16="fp16"),
                                           "diffusers": SimpleNamespace(ModularPipeline=SimpleNamespace(from_pretrained=self.factory)),
                                           "diffusers.utils": utils})
        runtime.start()
        self.addCleanup(runtime.stop)

    def test_success_after_validation(self):
        with patch.object(executor, "validate_video_artifact") as validate:
            reports = []
            def sink(report):
                validate.assert_called_once()
                reports.append(report)
            result = executor.execute_plan(self.plan, self.path, device="cpu", confirm_model_load=True,
                                           telemetry_sink=sink)
        self.assertEqual(result, self.path)
        self.assertEqual(len(reports), 1)
        self.assertEqual(reports[0]["artifact_sha256"], hashlib.sha256(b"fixture").hexdigest())
        self.assertFalse(reports[0]["generation_ready"])
        self.assertEqual(list(reports[0]["stage_host_wall_seconds"]),
                         ["model_loading", "input_preparation", "inference", "video_encoding", "video_validation"])
        self.assertEqual(len(reports[0]["memory_boundary_samples"]), 6)
        self.assertIsNone(reports[0]["peak_vram_bytes"])
        self.assertFalse(reports[0]["allocator_peak_counters_reset"])
        self.factory.assert_called_once_with(MODEL_IDS["base"], local_files_only=True)

    def test_failed_validation_has_no_report(self):
        sink = MagicMock()
        with patch.object(executor, "validate_video_artifact", side_effect=RuntimeError("invalid video")):
            with self.assertRaisesRegex(RuntimeError, "invalid video"):
                executor.execute_plan(self.plan, self.path, device="cpu", confirm_model_load=True,
                                      telemetry_sink=sink)
        sink.assert_not_called()

    def test_consent_gate_and_invalid_sink(self):
        sink = MagicMock()
        with self.assertRaises(RuntimeError):
            executor.execute_plan(self.plan, self.path, telemetry_sink=sink)
        with self.assertRaises(ValueError):
            executor.execute_plan(self.plan, self.path, confirm_model_load=True, telemetry_sink=False)
        self.factory.assert_not_called()
        sink.assert_not_called()

    def test_default_has_no_telemetry_work(self):
        with patch.object(executor, "validate_video_artifact"), patch.object(executor, "completed_artifact_telemetry") as capture:
            executor.execute_plan(self.plan, self.path, device="cpu", confirm_model_load=True)
        capture.assert_not_called()
