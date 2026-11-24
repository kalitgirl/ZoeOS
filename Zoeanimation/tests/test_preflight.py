"""Deterministic, offline tests. No video model or GPU is needed."""
from __future__ import annotations

import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from importlib import metadata
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from Zoeanimation.preflight import REGISTRY, PROFILES, inspect_environment, inspect_generation_host


class GenerationHostTests(unittest.TestCase):
    def test_host_eligibility_is_not_readiness(self):
        cases = [
            ("Darwin", "x86_64", "unsupported"),
            ("Darwin", "AMD64", "unsupported"),
            ("Darwin", "arm64", "candidate"),
            ("Linux", "x86_64", "candidate"),
            ("Windows", "AMD64", "candidate"),
            ("Linux", "aarch64", "unverified"),
            ("Unknown", "unknown", "unverified"),
        ]
        for system, machine, expected in cases:
            with self.subTest(system=system, machine=machine):
                host = inspect_generation_host(system, machine)
                self.assertEqual(host["official_modern_torch_pip"], expected)
                self.assertFalse(host["generation_ready"])
                self.assertFalse(host["core_ui_requires_generation"])

    def test_report_uses_current_host_and_preserves_exclusion(self):
        with patch("Zoeanimation.preflight.platform.system", return_value="Darwin"), patch(
            "Zoeanimation.preflight.platform.machine", return_value="x86_64"
        ):
            report = inspect_environment("hunyuanvideo").to_dict()
        self.assertEqual(report["status"], "blocked")
        self.assertEqual(report["generation_host"]["official_modern_torch_pip"], "unsupported")
        self.assertFalse(report["generation_ready"])
        self.assertFalse(report["state_modified"])


class PreflightTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
        # Dependency tests inject an eligible policy; the committed policy gate
        # is tested separately and remains disabled pending license clarification.
        self.registry["upstreams"]["ltx2"]["local_personal_enabled"] = True
        self.registry["upstreams"]["ltx2"]["uk_personal_use_compatible"] = True
        self.profiles = json.loads(PROFILES.read_text(encoding="utf-8"))
        self.registry_path = self.root / "registry.json"
        self.profiles_path = self.root / "profiles.json"
        self.versions = {
            "ltx-core": self.registry["upstreams"]["ltx2"]["recommended_version"],
            "ltx-pipelines": self.registry["upstreams"]["ltx2"]["recommended_version"],
            "diffusers": self.registry["upstreams"]["diffusers"]["recommended_version"],
            "torch": "2.7.0",
            "transformers": "5.14.1",
            "torchvision": "0.22.0",
            "torchaudio": "2.7.0",
        }

    def reader(self, name):
        if name not in self.versions:
            raise metadata.PackageNotFoundError(name)
        return self.versions[name]

    def inspect(self, adapter="ltx2", **kwargs):
        self.registry_path.write_text(json.dumps(self.registry), encoding="utf-8")
        self.profiles_path.write_text(json.dumps(self.profiles), encoding="utf-8")
        return inspect_environment(
            adapter,
            registry_path=self.registry_path,
            profiles_path=self.profiles_path,
            version_reader=kwargs.pop("version_reader", self.reader),
            **kwargs,
        )

    def source(self, text):
        path = self.root / "comfy"
        path.mkdir(exist_ok=True)
        (path / "comfyui_version.py").write_text(text, encoding="utf-8")
        return path

    def test_matching_ltx_dependencies_pass_only_when_policy_is_injected(self):
        report = self.inspect()
        self.assertTrue(report.dependency_checks_passed)
        data = report.to_dict()
        self.assertFalse(data["generation_ready"])
        self.assertFalse(data["state_modified"])
        self.assertEqual(data["parent_system"], "ZoeOS")
        self.assertEqual(data["component_type"], "sub_skill")
        self.assertEqual(data["observation"], "injected_inventory")
        self.assertIn("model_weights_and_checkpoint_encoder_pairing", data["not_verified"])
        self.assertEqual(json.loads(json.dumps(data))["status"], "passed")

    def test_ltx2_competing_application_policy_blocks_preflight(self):
        self.registry["upstreams"]["ltx2"]["local_personal_enabled"] = False
        self.registry["upstreams"]["ltx2"]["uk_personal_use_compatible"] = False
        report = self.inspect("ltx2")
        self.assertEqual(report.status, "blocked")
        self.assertFalse(report.dependency_checks_passed)
        self.assertEqual(report.checks[0].name, "project_policy")

    def test_matching_diffusers(self):
        self.assertTrue(self.inspect("diffusers").dependency_checks_passed)

    def test_wan_animate_2_preflight_checks_diffusers_and_torch_stack(self):
        report = self.inspect("wan_animate_2")
        self.assertTrue(any(c.name == "diffusers" and c.status == "passed" for c in report.checks))
        for name, version in (("torch", "2.7.0"), ("torchvision", "0.22.0"), ("torchaudio", "2.7.0")):
            self.assertTrue(any(c.name == name and c.status == "passed" and c.installed == version for c in report.checks))
        self.assertFalse(report.to_dict()["generation_ready"])

    def test_wan_animate_2_requires_diffusers_security_target(self):
        self.versions["diffusers"] = "0.42.0"
        report = self.inspect("wan_animate_2")
        self.assertTrue(any(c.name == "diffusers" and c.status == "blocked" and c.installed == "0.42.0" and c.required == ">=0.42.1" for c in report.checks))
        self.assertFalse(report.dependency_checks_passed)

    def test_cogvideox_private_personal_use_policy_blocks_preflight(self):
        report = self.inspect("cogvideox")
        self.assertEqual(report.status, "blocked")
        self.assertFalse(report.dependency_checks_passed)

    def test_liveportrait_private_personal_use_policy_blocks_preflight(self):
        report = self.inspect("liveportrait")
        self.assertEqual(report.status, "blocked")
        self.assertFalse(report.dependency_checks_passed)

    def test_wan_animate_2_missing_torch_is_needs_setup(self):
        del self.versions["torch"]
        report = self.inspect("wan_animate_2")
        self.assertTrue(any(c.name == "torch" and c.status == "needs_setup" for c in report.checks))
        self.assertFalse(report.dependency_checks_passed)

    def test_missing_all_packages_never_passes(self):
        self.versions.clear()
        report = self.inspect()
        self.assertFalse(report.dependency_checks_passed)
        self.assertEqual(report.status, "needs_setup")

    def test_missing_ltx_pipeline_is_reported(self):
        del self.versions["ltx-pipelines"]
        report = self.inspect()
        self.assertTrue(any(c.name == "ltx-pipelines" and c.status == "needs_setup" for c in report.checks))

    def test_missing_torchvision_is_reported(self):
        del self.versions["torchvision"]
        self.assertEqual(self.inspect().status, "needs_setup")

    def test_transformers_boundaries(self):
        for version, passes in [("5.8.0", True), ("5.14.1", True), ("5.7.9", False), ("5.15.0", False), ("5.14.2rc1", False)]:
            with self.subTest(version=version):
                self.versions["transformers"] = version
                self.assertEqual(self.inspect().dependency_checks_passed, passes)

    def test_torch_compatible_release_and_cuda_suffix(self):
        for version, passes in [("2.7.0+cu128", True), ("2.10.0+cu130", True), ("2.6.0", False), ("3.0.0", False)]:
            with self.subTest(version=version):
                self.versions["torch"] = version
                self.assertEqual(self.inspect().dependency_checks_passed, passes)

    def test_mixed_ltx_versions_need_validation(self):
        self.versions["ltx-pipelines"] = "0.1.0"
        self.assertEqual(self.inspect().status, "needs_validation")

    def test_newer_diffusers_does_not_auto_promote(self):
        self.versions["diffusers"] = "99.0.0"
        self.assertEqual(self.inspect("diffusers").status, "needs_validation")

    def test_local_fork_or_prerelease_is_not_same_pin(self):
        target = self.versions["diffusers"]
        for suffix in ["rc1", ".dev1", "+custom"]:
            with self.subTest(suffix=suffix):
                self.versions["diffusers"] = target + suffix
                self.assertEqual(self.inspect("diffusers").status, "needs_validation")

    def test_versions_follow_registry_not_code_constants(self):
        before = self.inspect("diffusers")
        self.registry["upstreams"]["diffusers"]["recommended_version"] = "77.0.0"
        self.versions["diffusers"] = "77.0.0"
        after = self.inspect("diffusers")
        self.assertTrue(after.dependency_checks_passed)
        self.assertNotEqual(before.registry_sha256, after.registry_sha256)

    def test_invalid_installed_versions_do_not_crash_or_pass(self):
        for value in [None, "", "not-a-version", 23, True]:
            with self.subTest(value=value):
                self.versions["diffusers"] = value
                self.assertEqual(self.inspect("diffusers").status, "needs_validation")

    def test_reader_failures_are_not_missing_or_success(self):
        def fail(_):
            raise RuntimeError("private detail must not leak")
        report = self.inspect("diffusers", version_reader=fail)
        self.assertEqual(report.status, "needs_validation")
        self.assertNotIn("private detail", json.dumps(report.to_dict()))

    def test_unknown_backend_blocks_without_inventory_access(self):
        report = self.inspect("not_registered", version_reader=lambda _: self.fail("Unexpected probe"))
        self.assertEqual(report.status, "blocked")

    def test_exclusions_win_even_with_spoofed_allow_flags(self):
        self.registry["upstreams"]["hunyuanvideo"]["local_personal_enabled"] = True
        self.registry["upstreams"]["hunyuanvideo"]["uk_personal_use_compatible"] = True
        for adapter in ["hunyuanvideo", "wav2lip"]:
            with self.subTest(adapter=adapter):
                report = self.inspect(adapter, version_reader=lambda _: self.fail("Unexpected probe"))
                self.assertEqual(report.status, "blocked")

    def test_required_policy_flags_are_strict(self):
        original = copy.deepcopy(self.registry)
        for key in ["local_personal_enabled", "uk_personal_use_compatible"]:
            for value in [False, "true", "false", 1, None]:
                with self.subTest(key=key, value=value):
                    self.registry = copy.deepcopy(original)
                    self.registry["upstreams"]["ltx2"][key] = value
                    self.assertEqual(self.inspect().status, "blocked")

    def test_territory_confirmation_never_implied(self):
        self.registry["upstreams"]["ltx2"]["requires_territory_confirmation"] = True
        self.assertEqual(self.inspect().status, "blocked")

    def test_missing_profile_is_not_ready(self):
        for adapter in ["wan21", "wan22", "ltx_video"]:
            with self.subTest(adapter=adapter):
                self.assertEqual(self.inspect(adapter).status, "needs_validation")
        for adapter in ["liveportrait", "cogvideox"]:
            with self.subTest(adapter=adapter):
                self.assertEqual(self.inspect(adapter).status, "blocked")

    def test_malformed_registry_and_duplicate_keys_fail_closed(self):
        for text in ["{", "[]", '{"schema_version":2,"schema_version":1}', '{"schema_version":true}', "x" * 1_000_001]:
            with self.subTest(text=text[:60]):
                self.registry_path.write_text(text, encoding="utf-8")
                report = inspect_environment("ltx2", registry_path=self.registry_path)
                self.assertEqual(report.status, "blocked")

    def test_missing_registry_fails_closed(self):
        report = inspect_environment("ltx2", registry_path=self.root / "absent.json")
        self.assertEqual(report.status, "blocked")

    def test_invalid_requirements_fail_closed(self):
        for requirement in ["this is invalid", "torch @ https://example.invalid/w.whl", "torch[gpu]>=2", "torch; sys_platform == 'linux'"]:
            with self.subTest(requirement=requirement):
                self.registry["upstreams"]["ltx2"]["dependency_constraints"] = [requirement]
                self.assertEqual(self.inspect().status, "blocked")

    def test_invalid_or_conflicting_profile_fails_closed(self):
        original = copy.deepcopy(self.profiles)
        for patch_value in [{"version_distributions": []}, {"source_version": {"file": "version.py", "symbol": "__version__"}}, {"additional_requirements": "torch"}]:
            with self.subTest(patch_value=patch_value):
                self.profiles = copy.deepcopy(original)
                self.profiles["profiles"]["ltx2"].update(patch_value)
                self.assertEqual(self.inspect().status, "blocked")

    def test_comfyui_needs_explicit_checkout(self):
        self.assertEqual(self.inspect("comfyui").status, "needs_setup")

    def test_comfyui_literal_version_passes(self):
        version = self.registry["upstreams"]["comfyui"]["recommended_version"]
        root = self.source(f'# version\n__version__ = "{version}"\n')
        self.assertTrue(self.inspect("comfyui", source_root=root).dependency_checks_passed)

    def test_comfyui_newer_version_needs_validation(self):
        root = self.source('__version__ = "99.1.0"\n')
        self.assertEqual(self.inspect("comfyui", source_root=root).status, "needs_validation")

    def test_source_code_is_never_executed(self):
        sentinel = self.root / "executed"
        root = self.source(f'from pathlib import Path\nPath({str(sentinel)!r}).write_text("bad")\n__version__ = "0.33.1"\n')
        self.assertEqual(self.inspect("comfyui", source_root=root).status, "needs_validation")
        self.assertFalse(sentinel.exists())

    def test_dynamic_duplicate_and_oversized_versions_rejected(self):
        for text in ['__version__ = str(12)', '__version__ = "1"\n__version__ = "2"', '# ' + 'x' * 16_385]:
            with self.subTest(text=text[:40]):
                root = self.source(text)
                self.assertEqual(self.inspect("comfyui", source_root=root).status, "needs_validation")

    def test_version_file_symlink_cannot_escape_root(self):
        outside = self.root / "outside.py"
        outside.write_text('__version__ = "0.33.1"', encoding="utf-8")
        root = self.root / "comfy"
        root.mkdir()
        (root / "comfyui_version.py").symlink_to(outside)
        self.assertEqual(self.inspect("comfyui", source_root=root).status, "needs_validation")

    def test_relative_path_escape_is_rejected(self):
        self.profiles["profiles"]["comfyui"]["source_version"]["file"] = "../outside.py"
        (self.root / "outside.py").write_text('__version__ = "0.33.1"', encoding="utf-8")
        root = self.source('__version__ = "0.33.1"')
        self.assertEqual(self.inspect("comfyui", source_root=root).status, "needs_validation")

    def test_no_network_commands_or_model_imports(self):
        before = {name for name in sys.modules if name.split(".")[0] in {"torch", "diffusers", "ltx_core", "ltx_pipelines"}}
        with patch("socket.create_connection", side_effect=AssertionError("network")), patch("subprocess.Popen", side_effect=AssertionError("process")):
            self.assertTrue(self.inspect().dependency_checks_passed)
        after = {name for name in sys.modules if name.split(".")[0] in {"torch", "diffusers", "ltx_core", "ltx_pipelines"}}
        self.assertEqual(before, after)

    def test_real_metadata_probe_labels_actual_interpreter(self):
        dist = self.root / "diffusers-88.0.0.dist-info"
        dist.mkdir()
        (dist / "METADATA").write_text("Metadata-Version: 2.1\nName: diffusers\nVersion: 88.0.0\n", encoding="utf-8")
        self.registry["upstreams"]["diffusers"]["recommended_version"] = "88.0.0"
        with patch.object(sys, "path", [str(self.root)] + sys.path):
            report = self.inspect("diffusers", version_reader=None)
        self.assertTrue(report.dependency_checks_passed)
        self.assertEqual(report.observation, "current_interpreter")

    def test_hashes_identify_the_bytes_checked_without_writes(self):
        report = self.inspect()
        before = self.registry_path.read_bytes()
        self.assertEqual(report.registry_sha256, hashlib.sha256(before).hexdigest())
        repeated = inspect_environment("ltx2", registry_path=self.registry_path, profiles_path=self.profiles_path, version_reader=self.reader)
        self.assertEqual(report, repeated)
        self.assertEqual(before, self.registry_path.read_bytes())

    def test_committed_registry_keeps_ltx2_policy_gate_without_state_changes(self):
        report = inspect_environment("ltx2", version_reader=self.reader)
        self.assertEqual(report.status, "blocked")
        self.assertFalse(report.dependency_checks_passed)
        self.assertEqual(report.registry_sha256, hashlib.sha256(REGISTRY.read_bytes()).hexdigest())
        self.assertFalse(report.to_dict()["state_modified"])

    def test_cli_without_packaging_returns_setup_not_traceback(self):
        run = subprocess.run([sys.executable, "-S", str(ROOT / "Zoeanimation/preflight.py"), "diffusers"], cwd=self.root, capture_output=True, text=True, timeout=15)
        self.assertEqual(run.returncode, 1, run.stderr)
        data = json.loads(run.stdout)
        self.assertEqual(data["status"], "needs_setup")
        self.assertEqual(data["checks"][-1]["name"], "packaging")

    def test_cli_exclusion_needs_neither_packaging_nor_inventory(self):
        run = subprocess.run([sys.executable, "-S", str(ROOT / "Zoeanimation/preflight.py"), "hunyuanvideo"], cwd=self.root, capture_output=True, text=True, timeout=15)
        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertEqual(json.loads(run.stdout)["status"], "blocked")


if __name__ == "__main__":
    unittest.main(verbosity=2)
