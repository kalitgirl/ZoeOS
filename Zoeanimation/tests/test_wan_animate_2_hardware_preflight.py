"""Offline tests for read-only Wan-Animate-2 GPU/cache preflight."""
from __future__ import annotations

from importlib import metadata
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from Zoeanimation.adapters.wan_animate_2 import hardware_preflight as preflight
from Zoeanimation.adapters.wan_animate_2.request import MODEL_IDS


class HardwarePreflightTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.cache = Path(temporary.name).resolve()

    def _create_cached_snapshot(self, preset="distilled"):
        model_dir = "models--" + MODEL_IDS[preset].replace("/", "--")
        snapshot = self.cache / model_dir / "snapshots" / "mock-hash"
        snapshot.mkdir(parents=True)
        (snapshot / "model_index.json").write_text('{"_class_name":"ModularPipeline"}')
        (snapshot / "transformer.safetensors").write_bytes(b"mock weights")
        return snapshot

    def _torch(self, *, available=True, bf16=True):
        torch = types.SimpleNamespace()
        torch.cuda = types.SimpleNamespace(
            is_available=lambda: available,
            is_bf16_supported=lambda: bf16,
            current_device=lambda: 0,
            get_device_properties=lambda device: types.SimpleNamespace(
                name="Mock GPU", total_memory=24 * 1024**3,
            ),
            mem_get_info=lambda device: (20 * 1024**3, 24 * 1024**3),
        )
        torch.version = types.SimpleNamespace(cuda="12.6")
        return torch

    def _inspect(self, *, torch=None, diffusers="0.42.1", preset="distilled"):
        if torch is None:
            torch = self._torch()

        def version(package):
            if package == "torch":
                return "2.7.0"
            if package == "diffusers":
                if diffusers is None:
                    raise metadata.PackageNotFoundError(package)
                return diffusers
            raise metadata.PackageNotFoundError(package)

        with patch.object(preflight.metadata, "version", side_effect=version), patch.object(
            preflight.importlib, "import_module", return_value=torch,
        ), patch.object(
            preflight.shutil, "which", side_effect=lambda name: "/usr/bin/" + name,
        ):
            return preflight.inspect_host(preset=preset, cache_root=self.cache)

    def test_no_snapshot_blocks_and_never_claims_generation_ready(self):
        report = self._inspect()
        self.assertIn("model_cache", report["blockers"])
        self.assertEqual(report["status"], "blocked")
        self.assertFalse(report["generation_ready"])
        self.assertFalse(list(self.cache.iterdir()), "preflight cannot download weights")

    def test_observed_hardware_and_partial_snapshot_require_render_review(self):
        snapshot = self._create_cached_snapshot()
        report = self._inspect()
        self.assertEqual(report["status"], "needs_gpu_render_and_visual_review")
        self.assertFalse(report["generation_ready"])
        self.assertEqual(report["checks"]["cuda"]["vram_total_bytes"], 24 * 1024**3)
        self.assertEqual(report["checks"]["model_cache"]["status"], "needs_review")
        self.assertEqual(report["checks"]["model_cache"]["snapshots"][0]["snapshot"], str(snapshot))

    def test_cuda_missing_blocks_before_any_model_loading(self):
        self._create_cached_snapshot()
        report = self._inspect(torch=self._torch(available=False))
        self.assertIn("cuda", report["blockers"])
        self.assertFalse(report["generation_ready"])

    def test_bf16_missing_blocks(self):
        self._create_cached_snapshot()
        report = self._inspect(torch=self._torch(bf16=False))
        self.assertIn("cuda", report["blockers"])
        self.assertFalse(report["checks"]["cuda"]["bf16_supported"])

    def test_old_diffusers_blocks(self):
        self._create_cached_snapshot()
        report = self._inspect(diffusers="0.41.0")
        self.assertIn("diffusers", report["blockers"])

    def test_missing_diffusers_blocks(self):
        self._create_cached_snapshot()
        report = self._inspect(diffusers=None)
        self.assertIn("diffusers", report["blockers"])

    def test_unrecognized_preset_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "preset"):
            self._inspect(preset="unknown")

    def test_cache_without_manifest_or_weights_is_not_accepted(self):
        model_dir = "models--" + MODEL_IDS["distilled"].replace("/", "--")
        snapshot = self.cache / model_dir / "snapshots" / "partial"
        snapshot.mkdir(parents=True)
        (snapshot / "model_index.json").write_text("{}")
        report = self._inspect()
        self.assertIn("model_cache", report["blockers"])


if __name__ == "__main__":
    unittest.main()
