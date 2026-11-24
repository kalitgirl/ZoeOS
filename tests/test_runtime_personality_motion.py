import unittest
from zoeos_ui.runtime import ZoeVisualRuntime


class RuntimePersonalityMotionTests(unittest.TestCase):
    def setUp(self):
        self.runtime = ZoeVisualRuntime()

    def test_owner_motion_updates_existing_avatar(self):
        before = self.runtime.avatar
        self.runtime.set_personality_presentation("creative", owner_authorized=True)
        result = self.runtime.apply_personality_motion(activity="speak",owner_authorized=True)
        self.assertIs(self.runtime.avatar,before)
        self.assertEqual(result["mode"],"creative")
        self.assertFalse(result["identity_changed"])
        self.assertIn("personality:creative",self.runtime.avatar.current.detail)

    def test_unauthorized_motion_rejected(self):
        self.assertIsNone(self.runtime.apply_personality_motion())
        self.assertEqual(self.runtime.avatar.current.state,"idle")

    def test_invalid_activity_rejected(self):
        with self.assertRaises(ValueError):
            self.runtime.apply_personality_motion(activity="unknown",owner_authorized=True)
