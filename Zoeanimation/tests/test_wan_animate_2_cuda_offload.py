"""Offline contract tests against official Wan-Animate-2 CUDA execution pattern.

Only mock objects are used. No Torch installation, model weights, or GPU.
"""
from __future__ import annotations

import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from Zoeanimation.adapters.wan_animate_2.executor import execute_plan
from Zoeanimation.adapters.wan_animate_2.request import (
    WanAnimate2Request, prepare_request,
)


class CudaOffloadContractTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        reference = self.root / "zoe.png"
        driving = self.root / "motion.mp4"
        reference.write_bytes(b"mock reference")
        driving.write_bytes(b"mock driving video")
        self.plan = prepare_request(WanAnimate2Request(
            reference_image=reference,
            driving_video=driving,
            prompt="Zoe follows the natural motion",
        ))
        self.output = self.root / "result.mp4"

    def _fake_modules(self, *, bf16=True, missing_offload=False):
        calls = []
        torch = types.ModuleType("torch")
        torch.bfloat16 = "bf16"
        torch.float16 = "fp16"
        torch.float32 = "fp32"
        torch.device = lambda name: "device:" + name
        torch.cuda = types.SimpleNamespace(
            is_available=lambda: True,
            is_bf16_supported=lambda: bf16,
        )

        class Component:
            def __init__(self, name):
                self.name = name

            def to(self, device):
                calls.append((self.name, "to", device))

        class Transformer:
            def enable_group_offload(self, **kwargs):
                calls.append(("transformer", "group_offload", kwargs))

            def compile_repeated_blocks(self, **kwargs):
                calls.append(("transformer", "compile", kwargs))

        class FakePipeline:
            @classmethod
            def from_pretrained(cls, model_id, **kwargs):
                calls.append(("from_pretrained", model_id, kwargs))
                return cls()

            def __init__(self):
                self.transformer = object() if missing_offload else Transformer()
                self.text_encoder = Component("text_encoder")
                self.image_encoder = Component("image_encoder")
                self.vae = Component("vae")

            def load_components(self, **kwargs):
                calls.append(("load_components", kwargs))

            def to(self, device):
                raise AssertionError("whole-pipeline CUDA transfer is prohibited")

            def __call__(self, **kwargs):
                calls.append(("generate", kwargs))
                return [["mock image frames"]]  # official output="videos" returns list

        diffusers = types.ModuleType("diffusers")
        diffusers.ModularPipeline = FakePipeline
        utils = types.ModuleType("diffusers.utils")
        utils.load_image = lambda path: ("image", path)
        utils.load_video = lambda path, return_fps: (["drive"], 24)

        def export_to_video(frames, path, fps):
            calls.append(("export", frames, fps))
            Path(path).write_bytes(b"mock mp4 bytes")

        utils.export_to_video = export_to_video
        return calls, {
            "torch": torch,
            "diffusers": diffusers,
            "diffusers.utils": utils,
        }

    def test_cuda_uses_block_offload_compilation_and_direct_video_output(self):
        calls, modules = self._fake_modules()
        with patch.dict(sys.modules, modules), patch(
            "Zoeanimation.adapters.wan_animate_2.executor.validate_video_artifact"
        ) as decode, patch(
            "Zoeanimation.adapters.wan_animate_2.executor.inspect_frame_variation"
        ) as variation, patch(
            "Zoeanimation.adapters.wan_animate_2.executor.validate_inputs"
        ) as source_check:
            source_check.return_value = {"image_dimensions": [1024, 1536]}
            result = execute_plan(
                self.plan, self.output, device="cuda", confirm_model_load=True,
            )
        self.assertEqual(result, self.output)
        self.assertTrue(self.output.is_file())
        offload = next(item for item in calls if item[0:2] == ("transformer", "group_offload"))
        self.assertEqual(offload[2], {
            "onload_device": "device:cuda", "offload_device": "device:cpu",
            "offload_type": "block_level", "use_stream": True,
        })
        self.assertIn(("transformer", "compile", {"fullgraph": False}), calls)
        for name in ("text_encoder", "image_encoder", "vae"):
            self.assertIn((name, "to", "cuda"), calls)
        generation = next(item for item in calls if item[0] == "generate")[1]
        self.assertEqual(generation["output"], "videos")
        self.assertEqual(generation["output_type"], "np")
        self.assertEqual(generation["segment_frame_length"], 81)
        self.assertTrue(decode.called)
        self.assertEqual(decode.call_args.kwargs["reference_size"], (1024, 1536))
        self.assertTrue(variation.called)
        source_check.assert_called_once_with(
            Path(self.plan.reference_image), Path(self.plan.driving_video),
            required_frames=81, output_fps=24,
        )

    def test_unsupported_bf16_fails_before_loading_checkpoint(self):
        calls, modules = self._fake_modules(bf16=False)
        with patch.dict(sys.modules, modules):
            with self.assertRaisesRegex(RuntimeError, "bf16 support"):
                execute_plan(
                    self.plan, self.output, device="cuda",
                    confirm_model_load=True,
                )
        self.assertFalse(calls)
        self.assertFalse(self.output.exists())

    def test_invalid_source_rejected_before_model_load(self):
        calls, modules = self._fake_modules()
        with patch.dict(sys.modules, modules), patch(
            "Zoeanimation.adapters.wan_animate_2.executor.validate_inputs",
            side_effect=RuntimeError("driving media invalid"),
        ):
            with self.assertRaisesRegex(RuntimeError, "driving media invalid"):
                execute_plan(
                    self.plan, self.output, device="cuda",
                    confirm_model_load=True,
                )
        self.assertFalse(calls, "model must not load with invalid media")
        self.assertFalse(self.output.exists())

    def test_missing_offload_api_fails_without_export(self):
        calls, modules = self._fake_modules(missing_offload=True)
        with patch.dict(sys.modules, modules), patch(
            "Zoeanimation.adapters.wan_animate_2.executor.validate_inputs"
        ):
            with self.assertRaisesRegex(RuntimeError, "offload/compilation API"):
                execute_plan(
                    self.plan, self.output, device="cuda",
                    confirm_model_load=True,
                )
        self.assertFalse(any(x[0] == "export" for x in calls))
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
