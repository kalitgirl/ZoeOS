"""Offline tests for the opt-in 81-frame smoke command."""
from __future__ import annotations

import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from Zoeanimation.wan_animate_2_smoke import run


class SmokeCommandTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.image = root / "zoe.png"
        self.video = root / "driving.mp4"
        self.output = root / "result.mp4"
        self.image.write_bytes(b"offline fixture")
        self.video.write_bytes(b"offline fixture")
        self.args = [
            "--reference-image", str(self.image),
            "--driving-video", str(self.video),
            "--output", str(self.output),
        ]

    def test_dry_run_does_not_load_or_render(self):
        with patch.dict(sys.modules, {"torch": None, "diffusers": None}):
            result = run(self.args)
        self.assertEqual(result["mode"], "dry_run")
        self.assertEqual(result["expected_frames"], 81)
        self.assertEqual(result["fps"], 24)
        self.assertFalse(result["generation_verified"])
        self.assertEqual(result["source_fingerprints"]["reference_image"]["size_bytes"], self.image.stat().st_size)
        self.assertTrue(result["visual_review_required"])
        self.assertFalse(self.output.exists())

    def test_execution_requires_explicit_consent(self):
        with self.assertRaisesRegex(ValueError, "confirm-model-load"):
            run(self.args + ["--execute"])
        self.assertFalse(self.output.exists())

    def test_reject_relative_output(self):
        args = self.args[:-1] + ["relative.mp4"]
        with self.assertRaisesRegex(ValueError, "absolute"):
            run(args)

    def test_gpu_execution_calls_gated_executor(self):
        fake_executor = types.ModuleType("Zoeanimation.adapters.wan_animate_2.executor")
        fake_validator = types.ModuleType("Zoeanimation.adapters.wan_animate_2.artifact_validation")
        fake_inputs = types.ModuleType("Zoeanimation.adapters.wan_animate_2.input_validation")
        calls = {}

        def execute(plan, output, *, device, confirm_model_load, cache_root=None):
            calls["execute"] = (plan.segment_frame_length, device, confirm_model_load, cache_root)
            output.write_bytes(b"mock artifact")
            return output

        def validate(path, *, width, height, fps, expected_frames, reference_size):
            calls["validate"] = (width, height, fps, expected_frames, reference_size)
            return {"decoded_frames": expected_frames}

        fake_executor.execute_plan = execute
        fake_validator.validate_video_artifact = validate
        fake_inputs.validate_inputs = lambda *args, **kwargs: {"image_dimensions": [1024, 1536]}
        with patch.dict(sys.modules, {
            "Zoeanimation.adapters.wan_animate_2.executor": fake_executor,
            "Zoeanimation.adapters.wan_animate_2.artifact_validation": fake_validator,
            "Zoeanimation.adapters.wan_animate_2.input_validation": fake_inputs,
        }), patch(
            "Zoeanimation.adapters.wan_animate_2.hardware_preflight.inspect_host",
            return_value={"blockers": [], "generation_ready": False},
        ) as probe:
            cache = self.output.parent / "custom-model-cache"
            result = run(self.args + [
                "--execute", "--confirm-model-load", "--cache-root", str(cache),
            ])
        probe.assert_called_once_with(preset="distilled", cache_root=cache)
        self.assertEqual(calls["execute"], (81, "cuda", True, cache))
        self.assertEqual(calls["validate"], (640, 800, 24, 81, (1024, 1536)))
        self.assertTrue(result["generation_verified"])
        self.assertTrue(result["sources_unchanged"])
        self.assertEqual(result["output_fingerprint"]["size_bytes"], len(b"mock artifact"))
        self.assertTrue(result["visual_review_required"])


    def test_changed_source_during_render_marks_evidence_unverified(self):
        fake_executor = types.ModuleType("Zoeanimation.adapters.wan_animate_2.executor")
        fake_validator = types.ModuleType("Zoeanimation.adapters.wan_animate_2.artifact_validation")
        fake_inputs = types.ModuleType("Zoeanimation.adapters.wan_animate_2.input_validation")

        def execute(plan, output, **kwargs):
            self.image.write_bytes(b"changed source during render")
            output.write_bytes(b"mock artifact")
            return output

        fake_executor.execute_plan = execute
        fake_validator.validate_video_artifact = lambda *args, **kwargs: {"decoded_frames": 81}
        fake_inputs.validate_inputs = lambda *args, **kwargs: {"image_dimensions": [640, 800]}
        with patch.dict(sys.modules, {
            "Zoeanimation.adapters.wan_animate_2.executor": fake_executor,
            "Zoeanimation.adapters.wan_animate_2.artifact_validation": fake_validator,
            "Zoeanimation.adapters.wan_animate_2.input_validation": fake_inputs,
        }), patch(
            "Zoeanimation.adapters.wan_animate_2.hardware_preflight.inspect_host",
            return_value={"blockers": [], "generation_ready": False},
        ):
            result = run(self.args + ["--execute", "--confirm-model-load"])
        self.assertFalse(result["sources_unchanged"])
        self.assertFalse(result["generation_verified"])
        self.assertIn("inconclusive", result["review_warning"])
        self.assertTrue(result["visual_review_required"])

    def test_explicit_host_report_uses_read_only_probe(self):
        with patch(
            "Zoeanimation.adapters.wan_animate_2.hardware_preflight.inspect_host",
            return_value={"blockers": ["cuda"], "generation_ready": False},
        ) as probe:
            result = run(self.args + ["--host-report"])
        self.assertEqual(result["mode"], "dry_run")
        self.assertEqual(result["host_preflight"]["blockers"], ["cuda"])
        probe.assert_called_once_with(preset="distilled", cache_root=None)
        self.assertFalse(self.output.exists())

    def test_execute_fails_closed_when_host_preflight_blocked(self):
        with patch(
            "Zoeanimation.adapters.wan_animate_2.hardware_preflight.inspect_host",
            return_value={"blockers": ["cuda", "model_cache"]},
        ):
            with self.assertRaisesRegex(RuntimeError, "Host preflight blocked"):
                run(self.args + ["--execute", "--confirm-model-load"])
        self.assertFalse(self.output.exists())



if __name__ == "__main__":
    unittest.main()
