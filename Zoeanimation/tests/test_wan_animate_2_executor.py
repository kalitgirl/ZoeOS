"""Offline executor contract tests with mocked Torch/Diffusers; no model or GPU use."""
from __future__ import annotations

import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from Zoeanimation.adapters.wan_animate_2.request import WanAnimate2Request, prepare_request
from Zoeanimation.adapters.wan_animate_2.executor import execute_plan


class ExecutorContractTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.image = self.root / "reference.png"
        self.video = self.root / "drive.mp4"
        self.image.write_bytes(b"fixture")
        self.video.write_bytes(b"fixture")
        self.plan = prepare_request(WanAnimate2Request(
            reference_image=self.image,
            driving_video=self.video,
            prompt="Zoe follows the motion",
        ))

    def test_model_load_requires_explicit_confirmation(self):
        with self.assertRaisesRegex(RuntimeError, "confirm_model_load"):
            execute_plan(self.plan, self.root / "result.mp4")

    def test_review_only_plan_cannot_be_promoted_or_modified(self):
        from dataclasses import replace
        for changed in (
            replace(self.plan, generation_ready=True),
            replace(self.plan, state_modified=True),
            replace(self.plan, adapter_id="other"),
            replace(self.plan, model_id="unregistered/model"),
        ):
            with self.subTest(changed=changed):
                with self.assertRaises(ValueError):
                    execute_plan(changed, self.root / "result.mp4", confirm_model_load=True)

    def test_device_and_output_path_validation_fail_before_runtime_import(self):
        with self.assertRaisesRegex(ValueError, "device"):
            execute_plan(self.plan, self.root / "result.mp4", device="tpu", confirm_model_load=True)
        with self.assertRaisesRegex(ValueError, "absolute local path"):
            execute_plan(self.plan, Path("relative.mp4"), confirm_model_load=True)
        with self.assertRaisesRegex(ValueError, "mp4 or .webm"):
            execute_plan(self.plan, self.root / "result.mov", confirm_model_load=True)

    def test_output_cannot_replace_driving_video(self):
        original = self.video.read_bytes()
        with self.assertRaisesRegex(ValueError, "must not replace a source input"):
            execute_plan(self.plan, self.video, confirm_model_load=True)
        self.assertEqual(self.video.read_bytes(), original)

    def test_output_cannot_replace_hardlinked_driving_video(self):
        alias = self.root / "alias.mp4"
        alias.hardlink_to(self.video)
        with self.assertRaisesRegex(ValueError, "must not replace a source input"):
            execute_plan(self.plan, alias, confirm_model_load=True)

    def test_cuda_unavailable_fails_closed(self):
        fake_torch = types.SimpleNamespace(
            bfloat16="bf16", float16="fp16", float32="fp32",
            cuda=types.SimpleNamespace(is_available=lambda: False, is_bf16_supported=lambda: False),
        )
        fake_diffusers = types.ModuleType("diffusers")
        fake_diffusers.ModularPipeline = object
        fake_utils = types.ModuleType("diffusers.utils")
        fake_utils.export_to_video = lambda *args, **kwargs: None
        fake_utils.load_image = lambda path: ("image", path)
        fake_utils.load_video = lambda path, return_fps: (["frames"], 25)
        with patch.dict(sys.modules, {"torch": fake_torch, "diffusers": fake_diffusers, "diffusers.utils": fake_utils}):
            with self.assertRaisesRegex(RuntimeError, "CUDA was selected"):
                execute_plan(self.plan, self.root / "cuda-result.mp4", device="cuda", confirm_model_load=True)

    def test_pipeline_empty_video_result_fails_without_export(self):
        calls = {"export": False}
        class FakePipeline:
            @classmethod
            def from_pretrained(cls, model_id, **kwargs):
                return cls()
            def load_components(self, **kwargs):
                pass
            def to(self, device):
                pass
            def __call__(self, **kwargs):
                return types.SimpleNamespace(videos=[None])
        fake_torch = types.SimpleNamespace(
            bfloat16="bf16", float16="fp16", float32="fp32",
            cuda=types.SimpleNamespace(is_available=lambda: False, is_bf16_supported=lambda: False),
        )
        fake_diffusers = types.ModuleType("diffusers")
        fake_diffusers.ModularPipeline = FakePipeline
        fake_utils = types.ModuleType("diffusers.utils")
        fake_utils.export_to_video = lambda *args, **kwargs: calls.update(export=True)
        fake_utils.load_image = lambda path: ("image", path)
        fake_utils.load_video = lambda path, return_fps: (["frames"], 25)
        with patch.dict(sys.modules, {"torch": fake_torch, "diffusers": fake_diffusers, "diffusers.utils": fake_utils}):
            with self.assertRaisesRegex(RuntimeError, "no video frames"):
                execute_plan(self.plan, self.root / "empty-result.mp4", device="mps", confirm_model_load=True)
        self.assertFalse(calls["export"])

    def test_mocked_runtime_uses_local_cache_only_and_exports_artifact(self):
        calls = {}

        class FakePipeline:
            @classmethod
            def from_pretrained(cls, model_id, **kwargs):
                calls["from_pretrained"] = (model_id, kwargs)
                return cls()

            def load_components(self, **kwargs):
                calls["load_components"] = kwargs

            def to(self, device):
                calls["device"] = device

            def __call__(self, **kwargs):
                calls["generation"] = kwargs
                return types.SimpleNamespace(videos=[["frame"]])

        fake_torch = types.SimpleNamespace(
            bfloat16="bf16",
            float16="fp16",
            float32="fp32",
            cuda=types.SimpleNamespace(
                is_available=lambda: False,
                is_bf16_supported=lambda: False,
            ),
        )

        def export_to_video(frames, path, fps):
            calls["export"] = (frames, fps)
            Path(path).write_bytes(b"mock-video")

        fake_diffusers = types.ModuleType("diffusers")
        fake_diffusers.ModularPipeline = FakePipeline
        fake_utils = types.ModuleType("diffusers.utils")
        fake_utils.export_to_video = export_to_video
        fake_utils.load_image = lambda path: ("image", path)
        fake_utils.load_video = lambda path, return_fps: (["frames"], 25)

        with patch.dict(sys.modules, {
            "torch": fake_torch,
            "diffusers": fake_diffusers,
            "diffusers.utils": fake_utils,
        }), patch(
            "Zoeanimation.adapters.wan_animate_2.executor.validate_video_artifact"
        ) as validate, patch(
            "Zoeanimation.adapters.wan_animate_2.executor.inspect_frame_variation"
        ) as variation:
            result = execute_plan(
                self.plan, self.root / "mock-result.mp4",
                device="mps", confirm_model_load=True,
                cache_root=self.root / "custom-cache",
            )
        # The export must be verified at an unpublished staging path.
        staged = Path(validate.call_args.args[0])
        self.assertNotEqual(staged, self.root / "mock-result.mp4")
        self.assertEqual(staged.parent, self.root)
        self.assertEqual(staged.suffix, ".mp4")
        validate.assert_called_once_with(
            staged,
            width=self.plan.width,
            height=self.plan.height,
            fps=self.plan.fps,
            expected_frames=self.plan.segment_frame_length,
        )
        variation.assert_called_once_with(
            staged, expected_frames=self.plan.segment_frame_length,
        )
        self.assertFalse(staged.exists(), "temporary render must be cleaned up")

        self.assertEqual(result, self.root / "mock-result.mp4")
        self.assertTrue(result.is_file())
        self.assertEqual(calls["from_pretrained"][1], {
            "local_files_only": True, "cache_dir": str(self.root / "custom-cache"),
        })
        self.assertEqual(calls["load_components"], {
            "dtype": "fp16", "local_files_only": True,
            "cache_dir": str(self.root / "custom-cache"),
        })
        self.assertEqual(calls["device"], "mps")
        self.assertEqual(calls["generation"]["driving_video_fps"], 25)
        self.assertEqual(calls["generation"]["output_type"], "np")
        self.assertEqual(calls["export"][1], self.plan.fps)


if __name__ == "__main__":
    unittest.main(verbosity=2)
