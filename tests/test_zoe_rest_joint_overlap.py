"""Provenance and fail-closed behavior for source-art joint overlap measurement."""
from __future__ import annotations
import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
FILE=ROOT/"scripts/audit_zoe_rest_joint_overlap.py"

class JointOverlapAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec=importlib.util.spec_from_file_location("zoe_joint_audit", FILE)
        cls.m=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.m)

    def test_source_is_pinned_and_all_eight_joints_defined(self):
        self.assertEqual(len(self.m.BASE_HASH), 64)
        self.assertEqual(set(self.m.PAIRS), {"knee","ankle","elbow","wrist"})
        self.assertEqual(self.m.PREFIX, "Zoe_Base_2D_Rig/")

    def test_bad_radius_and_untrusted_sources_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"unexpected.zip"
            path.write_bytes(b"not owner's Zoe layers")
            with self.assertRaisesRegex(ValueError, "radius"):
                self.m.audit(path,7)
            with self.assertRaisesRegex(ValueError, "digest"):
                self.m.audit(path,24)
            with self.assertRaisesRegex(ValueError, "radius"):
                self.m.audit(path,65)

    def test_documented_audit_scope_is_rest_only(self):
        text=FILE.read_text()
        self.assertIn("Rest alpha overlap does not prove",text)
        self.assertIn("Foot-contact drift must be measured",text)

if __name__=="__main__":
    unittest.main()
