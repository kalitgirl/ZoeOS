import unittest
from Zoeanimation.adapters.ltx2.rig_validation import (
    Joint, REQUIRED, LIMITS, validate_hierarchy, validate_angle,
)

class RigValidationTests(unittest.TestCase):
    def skeleton(self, **changes):
        return [Joint(name, parent) for name, parent in (REQUIRED | changes).items()]

    def test_complete_skeleton(self):
        self.assertEqual(validate_hierarchy(self.skeleton()), ())

    def test_missing_finger(self):
        joints = [j for j in self.skeleton() if j.name != "left_index_pip"]
        self.assertIn("Missing joint: left_index_pip", validate_hierarchy(joints))

    def test_wrong_parent(self):
        self.assertIn("Incorrect parent: right_wrist",
                      validate_hierarchy(self.skeleton(right_wrist="chest")))

    def test_cycle(self):
        self.assertTrue(any(e.startswith("Cycle at:") for e in
                            validate_hierarchy(self.skeleton(spine="head"))))

    def test_disconnected(self):
        self.assertIn("Disconnected joint: extra",
                      validate_hierarchy(self.skeleton(extra=None)))

    def test_missing_ancestor(self):
        self.assertIn("Missing ancestor: extra",
                      validate_hierarchy(self.skeleton(extra="absent")))

    def test_duplicate(self):
        self.assertIn("Invalid or duplicate joint: pelvis",
                      validate_hierarchy(self.skeleton() + [Joint("pelvis", None)]))

    def test_all_angle_boundaries(self):
        for (joint, axis), (low, high) in LIMITS.items():
            with self.subTest(joint=joint, axis=axis):
                self.assertTrue(validate_angle(joint, axis, low))
                self.assertTrue(validate_angle(joint, axis, high))
                self.assertFalse(validate_angle(joint, axis, low - 0.01))
                self.assertFalse(validate_angle(joint, axis, high + 0.01))

    def test_invalid_angles(self):
        for value in (float("nan"), float("inf"), -float("inf"), True, "30", None):
            self.assertFalse(validate_angle("left_index_mcp", "flexion", value))

    def test_unknown_axis(self):
        self.assertFalse(validate_angle("left_index_mcp", "unknown", 0))

    def test_unknown_joint(self):
        self.assertFalse(validate_angle("unknown", "flexion", 0))

if __name__ == "__main__":
    unittest.main()
