"""Offline regression tests for model catalog and paired-file diagnostics."""
from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from Zoeanimation import model_profiles as models


class ModelProfileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.registry = self.root / "registry.json"
        self.models_root = self.root / "models"
        self.models_root.mkdir()
        self.profile_id = "wan22-lightx2v-4step-uncensored"
        self.profile = {
            "name": "Wan2.2 LightX2V 4Step Uncensored", "adapter_id": "wan22",
            "execution_backend": "comfyui", "artifact_type": "paired_lora",
            "local_models_env": "ZOEANIMATION_COMFYUI_MODELS_PATH",
            "files": [
                {"role": role, "filename": f"Wan2.2_LightX2V_{branch}_n54vv.safetensors",
                 "relative_path": f"loras/Wan2.2_LightX2V_{branch}_n54vv.safetensors",
                 "size_bytes": 1_245_752_600}
                for role, branch in (("high_noise", "high"), ("low_noise", "low"))
            ],
        }
        self.catalog = {"schema_version": 1, "profiles": {self.profile_id: self.profile}}
        self.write_catalog()
        self.registry_patch = patch.object(models, "REGISTRY", self.registry)
        self.registry_patch.start()
        self.addCleanup(self.registry_patch.stop)

    def write_catalog(self):
        self.registry.write_text(json.dumps(self.catalog), encoding="utf-8")

    def create_file(self, index, size=None):
        item = self.profile["files"][index]
        path = self.models_root / item["relative_path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as stream:
            stream.truncate(item["size_bytes"] if size is None else size)
        return path

    def inspect(self, **kwargs):
        return models.inspect_profile(self.profile_id, **kwargs)

    def cli(self, args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), patch.dict("os.environ", {}, clear=True):
            code = models.main(args)
        return code, json.loads(output.getvalue())

    def test_catalog_discovery_and_unknown_profile(self):
        self.assertEqual(models.list_profiles()[0]["profile_id"], self.profile_id)
        self.assertEqual(models.get_profile(self.profile_id)["execution_backend"], "comfyui")
        with self.assertRaisesRegex(ValueError, "Unknown animation model profile"):
            models.get_profile("missing")

    def test_absent_root_and_existing_empty_directory_need_setup(self):
        for kwargs in ({"env": {}}, {"models_root": self.models_root}):
            with self.subTest(kwargs=kwargs):
                report = self.inspect(**kwargs)
                self.assertEqual(report["status"], "needs_setup")
                self.assertFalse(report["local_pair_present"])
                self.assertFalse(report["generation_ready"])

    def test_missing_one_branch_and_wrong_sizes(self):
        self.create_file(0)
        report = self.inspect(models_root=self.models_root)
        self.assertEqual([check["status"] for check in report["checks"]], ["passed", "needs_setup"])
        for size in (0, 64, 1_245_752_601):
            with self.subTest(size=size):
                self.create_file(1, size)
                report = self.inspect(models_root=self.models_root)
                self.assertFalse(report["local_pair_present"])
                self.assertEqual(report["checks"][1]["observed_size_bytes"], size)

    def test_directory_is_not_a_model_file(self):
        self.create_file(0)
        (self.models_root / self.profile["files"][1]["relative_path"]).mkdir()
        self.assertFalse(self.inspect(models_root=self.models_root)["local_pair_present"])

    def test_complete_sparse_pair_never_enables_generation(self):
        paths = [self.create_file(index) for index in (0, 1)]
        report = self.inspect(models_root=self.models_root)
        self.assertTrue(report["local_pair_present"])
        self.assertEqual(report["status"], "needs_validation")
        self.assertFalse(report["generation_ready"])
        self.assertFalse(report["state_modified"])
        self.assertIn("safetensors_content_and_integrity", report["not_verified"])
        self.assertEqual([path.stat().st_size for path in paths], [1_245_752_600] * 2)

    def test_supplied_empty_env_does_not_use_process_environment(self):
        self.create_file(0)
        self.create_file(1)
        with patch.dict("os.environ", {self.profile["local_models_env"]: str(self.models_root)}):
            self.assertTrue(self.inspect()["local_pair_present"])
            self.assertFalse(self.inspect(env={})["local_pair_present"])
        self.assertTrue(self.inspect(env={self.profile["local_models_env"]: str(self.models_root)})["local_pair_present"])
        self.assertTrue(self.inspect(models_root=self.models_root, env={})["local_pair_present"])

    def test_catalog_rejects_invalid_schema_roles_sizes_and_paths(self):
        cases = (
            ("relative_path", "../outside.safetensors"),
            ("relative_path", "/outside.safetensors"),
            ("relative_path", "loras/other.safetensors"),
            ("relative_path", "loras\\outside.safetensors"),
            ("size_bytes", True), ("size_bytes", 0), ("role", "low_noise"),
        )
        original = dict(self.profile["files"][0])
        for key, value in cases:
            with self.subTest(key=key, value=value):
                self.profile["files"][0] = {**original, key: value}
                self.write_catalog()
                with self.assertRaises(ValueError):
                    models.list_profiles()
        self.profile["files"][0] = original
        self.catalog["schema_version"] = True
        self.write_catalog()
        with self.assertRaises(ValueError):
            models.list_profiles()

    def test_nul_filename_is_rejected_before_listing_or_inspecting_local_files(self):
        item = self.profile["files"][0]
        item["filename"] = "broken\x00.safetensors"
        item["relative_path"] = "loras/" + item["filename"]
        self.write_catalog()
        with self.assertRaisesRegex(ValueError, "Model file path must be relative and match its filename"):
            models.list_profiles()
        code, output = self.cli([self.profile_id, "--models-root", str(self.models_root)])
        self.assertEqual((code, output["status"]), (1, "blocked"))
        self.assertFalse(output["generation_ready"])
        self.assertIn("Model file path", output["error"])

    def test_duplicate_json_keys_and_oversized_registry_rejected(self):
        for raw in ('{"schema_version":1,"schema_version":1,"profiles":{}}', " " * 1_000_001):
            with self.subTest(raw_size=len(raw)):
                self.registry.write_text(raw, encoding="utf-8")
                with self.assertRaises(ValueError):
                    models.list_profiles()

    def test_symlink_escape_is_not_present(self):
        outside = self.root / "outside.safetensors"
        with outside.open("wb") as stream:
            stream.truncate(self.profile["files"][0]["size_bytes"])
        path = self.models_root / self.profile["files"][0]["relative_path"]
        path.parent.mkdir()
        path.symlink_to(outside)
        self.create_file(1)
        report = self.inspect(models_root=self.models_root)
        self.assertFalse(report["local_pair_present"])
        self.assertIn("escapes", report["checks"][0]["detail"])

    def test_cli_exit_codes_and_json(self):
        code, output = self.cli(["--list"])
        self.assertEqual(code, 0)
        self.assertEqual(output["profiles"][0]["profile_id"], self.profile_id)
        code, output = self.cli([self.profile_id])
        self.assertEqual((code, output["status"]), (2, "needs_setup"))
        self.create_file(0)
        self.create_file(1)
        code, output = self.cli([self.profile_id, "--models-root", str(self.models_root)])
        self.assertEqual((code, output["status"]), (3, "needs_validation"))
        self.assertFalse(output["generation_ready"])
        for args in (["unknown"], [], ["--list", self.profile_id]):
            with self.subTest(args=args):
                code, output = self.cli(args)
                self.assertEqual((code, output["status"]), (1, "blocked"))
                self.assertFalse(output["generation_ready"])

    def test_cli_symlink_loop_models_root_returns_blocked_json(self):
        loop = self.root / "loop"
        loop.symlink_to(loop)
        code, output = self.cli([self.profile_id, "--models-root", str(loop)])
        self.assertEqual((code, output["status"]), (1, "blocked"))
        self.assertFalse(output["generation_ready"])
        self.assertIn("Symlink loop", output["error"])


if __name__ == "__main__":
    unittest.main()
