import copy
import unittest

from Zoeanimation.component_inventory import REQUIRED
from Zoeanimation.component_lock import build_component_lock


class ComponentLockTests(unittest.TestCase):
    def setUp(self):
        self.integrity = {
            "status": "matched", "bytes_match_expected": True,
            "manifest_digest_matched": True, "manifest_sha256": "a" * 64,
            "revision": "b" * 40, "model_id": "Wan-AI/fixture",
            "component_inventory": {"status": "declared_references_matched",
                "components": [
                    {"name": name, "status": "declared_snapshot_match",
                     "repository": "Wan-AI/fixture", "declared_revision": "b" * 40,
                     "library": "diffusers", "class_name": "Fixture", "subfolder": name}
                    for name in sorted(REQUIRED)]}}

    def test_deterministic_lock(self):
        first = build_component_lock(self.integrity)
        self.integrity["component_inventory"]["components"].reverse()
        second = build_component_lock(self.integrity)
        self.assertEqual(first, second)
        self.assertEqual(first["status"], "declared_references_locked")
        self.assertEqual(len(first["lock_sha256"]), 64)
        self.assertFalse(first["component_dependencies_verified"])
        self.assertFalse(first["generation_ready"])

    def test_manifest_change_changes_lock(self):
        first = build_component_lock(self.integrity)
        self.integrity["manifest_sha256"] = "c" * 64
        self.assertNotEqual(first["lock_sha256"], build_component_lock(self.integrity)["lock_sha256"])

    def test_unverified_snapshot(self):
        self.integrity["bytes_match_expected"] = False
        self.assertIsNone(build_component_lock(self.integrity)["lock_sha256"])

    def test_unresolved_inventory(self):
        self.integrity["component_inventory"]["status"] = "needs_validation"
        self.assertIn("unresolved_component_references", build_component_lock(self.integrity)["reasons"])

    def test_missing_duplicate_component(self):
        rows = self.integrity["component_inventory"]["components"]
        rows[-1] = copy.deepcopy(rows[0])
        self.assertIn("invalid_component_coverage", build_component_lock(self.integrity)["reasons"])

    def test_mutable_external_and_unsafe_references(self):
        for key, value in (("declared_revision", "main"), ("repository", "Other/model"),
                           ("subfolder", "../escape"), ("library", "custom_module")):
            with self.subTest(key=key):
                report = copy.deepcopy(self.integrity)
                report["component_inventory"]["components"][0][key] = value
                self.assertIsNone(build_component_lock(report)["lock_sha256"])
