"""Contracts for instruction-only development workflows and deferred integrations."""

import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from smoke_test_skill_package_layout import validate_packages
from zoeos_integration.skill_manifest import load_manifest
from zoeos_integration.skill_registry import SkillRegistry
from zoeos_integration.skill_execution import SkillExecutionController


EXPECTED = {
    "dev-batch": ("batch", False),
    "dev-debug": ("debug", False),
    "dev-keybindings": ("keybindings-help", False),
    "dev-loop": ("loop", True),
    "dev-placeholder-text": ("lorem-ipsum", False),
    "dev-memory-review": ("remember", False),
    "dev-schedule": ("schedule", True),
    "dev-simplify": ("simplify", False),
    "dev-skillify": ("skillify", False),
    "dev-stuck": ("stuck", False),
    "dev-config": ("update-config", False),
    "dev-verify": ("verify", False),
    "dev-browser": ("claude-in-chrome", True),
    "dev-api": ("claude-api", True),
}


class DevelopmentSkillAdaptationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry, cls.ids = SkillRegistry.discover(ROOT / "skills")

    def test_each_workflow_is_a_separate_valid_package(self):
        package_ids = set(validate_packages(ROOT / "skills"))
        for folder, (original, disabled) in EXPECTED.items():
            with self.subTest(folder=folder):
                path = ROOT / "skills" / folder
                manifest = load_manifest(path / "manifest.json")
                self.assertIn(manifest.skill_id, package_ids)
                self.assertEqual(manifest.skill_id, folder.replace("-", "_"))
                self.assertEqual(manifest.metadata["source_skill"], original)
                self.assertEqual(manifest.status, "disabled" if disabled else "experimental")
                self.assertEqual(manifest.user_surface, "single_chatbox")
                self.assertFalse(manifest.independent_app)
                self.assertIsNone(manifest.entrypoint)
                self.assertEqual(manifest.metadata["execution_mode"], "instruction_only")
                self.assertFalse(manifest.metadata["chat_executor_connected"])
                self.assertFalse(manifest.metadata["model_write_authority"])
                self.assertFalse(manifest.metadata["model_process_authority"])
                self.assertEqual(manifest.permissions, ("files.read",))
                self.assertFalse(manifest.dependencies)
                self.assertTrue(manifest.metadata["required_host_capabilities"])

    def test_discovery_exposes_only_ten_instruction_workflows(self):
        discovered = {sid for sid in self.ids if sid.startswith("dev_")}
        expected = {folder.replace("-", "_") for folder, (_, disabled) in EXPECTED.items() if not disabled}
        self.assertEqual(discovered, expected)
        for sid in expected:
            self.assertIsNone(self.registry.get(sid).metadata["entrypoint"])
            readiness = self.registry.readiness(sid, online=False, granted_permissions={"files.read"})
            self.assertTrue(readiness.ready)
            self.assertIn("experimental_skill", readiness.warnings)

    def test_disabled_integrations_cannot_execute_even_with_permissions(self):
        calls = []
        controller = SkillExecutionController(
            self.registry, online=True,
            granted_permissions={"files.read", "workspace.write", "process.execute", "network.access"},
        )
        for folder, (_, disabled) in EXPECTED.items():
            if not disabled:
                continue
            with self.subTest(folder=folder):
                receipt = controller.execute(folder.replace("-", "_"), lambda payload: calls.append(payload))
                self.assertEqual(receipt.status, "blocked")
                self.assertIn("skill_not_registered", receipt.blockers)
                self.assertFalse(receipt.started)
        self.assertEqual(calls, [])

    def test_discovery_does_not_grant_file_permission(self):
        calls = []
        controller = SkillExecutionController(self.registry, online=False)
        for folder, (_, disabled) in EXPECTED.items():
            if disabled:
                continue
            with self.subTest(folder=folder):
                receipt = controller.execute(folder.replace("-", "_"), lambda payload: calls.append(payload))
                self.assertEqual(receipt.status, "blocked")
                self.assertIn("permission_missing:files.read", receipt.blockers)
                self.assertFalse(receipt.started)
        self.assertEqual(calls, [])

    def test_provenance_and_local_references_are_complete(self):
        source_names = set()
        for folder, (original, _) in EXPECTED.items():
            path = ROOT / "skills" / folder
            manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
            source_names.add(manifest["metadata"]["source_skill"])
            self.assertEqual(manifest["metadata"]["source_commit"], "9b69e6c3d740678415ab1e4a246b4d1d3fcccb63")
            instructions = (path / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn("../../docs/DEVELOPMENT_SKILL_ADAPTATIONS.md", instructions)
            self.assertTrue((path / "../../docs/DEVELOPMENT_SKILL_ADAPTATIONS.md").is_file())
            for test_path in manifest["tests"]:
                self.assertTrue((ROOT / test_path).is_file(), test_path)
        self.assertEqual(len(source_names), 14)


if __name__ == "__main__":
    unittest.main()

