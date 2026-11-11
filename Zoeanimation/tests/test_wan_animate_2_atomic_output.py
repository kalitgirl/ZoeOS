"""Offline transactional output tests; no model, GPU or encoder required."""
from __future__ import annotations

import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from Zoeanimation.adapters.wan_animate_2.request import (
    WanAnimate2Request, prepare_request,
)
from Zoeanimation.adapters.wan_animate_2.executor import execute_plan


class AtomicWanArtifactTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.reference = self.root / "zoe.png"
        self.driving = self.root / "motion.mp4"
        self.output = self.root / "zoe-final.mp4"
        self.reference.write_bytes(b"mock image")
        self.driving.write_bytes(b"mock driving clip")
        self.plan = prepare_request(WanAnimate2Request(
            reference_image=self.reference,
            driving_video=self.driving,
            prompt="Zoe animated naturally",
        ))

    def _execute(self, fail_at=None):
        calls = []

        class FakePipeline:
            @classmethod
            def from_pretrained(cls, model_id, **kwargs):
                self_ref = cls()
                return self_ref

            def load_components(self, **kwargs):
                pass

            def to(self, device):
                pass

            def __call__(self, **kwargs):
                return types.SimpleNamespace(videos=[["mock frames"]])

        torch = types.SimpleNamespace(
            bfloat16="bf16", float16="fp16", float32="fp32",
            cuda=types.SimpleNamespace(
                is_available=lambda: False,
                is_bf16_supported=lambda: False,
            ),
        )
        diffusers = types.ModuleType("diffusers")
        diffusers.ModularPipeline = FakePipeline
        utils = types.ModuleType("diffusers.utils")
        utils.load_image = lambda path: ("image", path)
        utils.load_video = lambda path, return_fps: (["frames"], 24)

        def export(frames, path, fps):
            calls.append(("export", Path(path)))
            Path(path).write_bytes(b"new validated render")
            if fail_at == "export":
                raise RuntimeError("mock encoder failed")

        def probe(path, **kwargs):
            calls.append(("probe", Path(path)))
            if fail_at == "probe":
                raise RuntimeError("mock probe failed")

        def variation(path, **kwargs):
            calls.append(("variation", Path(path)))
            if fail_at == "motion":
                raise RuntimeError("mock motion validation failed")

        utils.export_to_video = export
        with patch.dict(sys.modules, {
            "torch": torch,
            "diffusers": diffusers,
            "diffusers.utils": utils,
        }), patch(
            "Zoeanimation.adapters.wan_animate_2.executor.validate_video_artifact",
            side_effect=probe,
        ), patch(
            "Zoeanimation.adapters.wan_animate_2.executor.inspect_frame_variation",
            side_effect=variation,
        ):
            if fail_at is not None:
                with self.assertRaisesRegex(RuntimeError, "mock"):
                    execute_plan(
                        self.plan, self.output,
                        device="mps", confirm_model_load=True,
                    )
                result = None
            else:
                result = execute_plan(
                    self.plan, self.output,
                    device="mps", confirm_model_load=True,
                )
        return result, calls

    def _assert_no_staging(self):
        self.assertEqual(
            list(self.root.glob(".zoe-final.*.mp4")), [],
            "unpublished temporary video was not cleaned up",
        )

    def test_previous_render_survives_export_failure(self):
        self.output.write_bytes(b"previous good render")
        _, calls = self._execute(fail_at="export")
        self.assertEqual([c[0] for c in calls], ["export"])
        self.assertEqual(self.output.read_bytes(), b"previous good render")
        self._assert_no_staging()

    def test_previous_render_survives_decode_failure(self):
        self.output.write_bytes(b"previous good render")
        _, calls = self._execute(fail_at="probe")
        self.assertEqual([c[0] for c in calls], ["export", "probe"])
        self.assertEqual(self.output.read_bytes(), b"previous good render")
        self._assert_no_staging()

    def test_previous_render_survives_frozen_video_rejection(self):
        self.output.write_bytes(b"previous good render")
        _, calls = self._execute(fail_at="motion")
        self.assertEqual(
            [c[0] for c in calls], ["export", "probe", "variation"],
        )
        self.assertEqual(self.output.read_bytes(), b"previous good render")
        self._assert_no_staging()

    def test_failed_first_render_never_creates_public_output(self):
        self.assertFalse(self.output.exists())
        self._execute(fail_at="probe")
        self.assertFalse(self.output.exists())
        self._assert_no_staging()

    def test_verified_render_atomically_replaces_previous_output(self):
        self.output.write_bytes(b"previous good render")
        result, calls = self._execute()
        self.assertEqual(result, self.output)
        self.assertEqual(self.output.read_bytes(), b"new validated render")
        self.assertEqual(
            [c[0] for c in calls], ["export", "probe", "variation"],
        )
        self.assertEqual(calls[0][1], calls[1][1])
        self.assertEqual(calls[1][1], calls[2][1])
        self.assertNotEqual(calls[0][1], self.output)
        self.assertFalse(calls[0][1].exists())
        self._assert_no_staging()


if __name__ == "__main__":
    unittest.main()
