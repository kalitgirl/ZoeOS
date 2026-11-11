import unittest
from zoeos_integration.personality import Personality
from zoeos_integration.motion_personality import direct_motion


class MotionPersonalityTests(unittest.TestCase):
    def test_default_character_has_recognisable_movement(self):
        result = direct_motion(Personality(), activity="walk")
        self.assertEqual(result.posture, "relaxed-open")
        self.assertEqual(result.locomotion, "light-bouncy")

    def test_context_changes_gestures_not_identity(self):
        personality = Personality()
        everyday = direct_motion(personality, activity="speak")
        struggling = direct_motion(personality, activity="speak", context="struggling")
        self.assertNotEqual(everyday.gesture, struggling.gesture)
        self.assertEqual(personality.traits["kindness"], 0.9)

    def test_invalid_activity_rejected(self):
        with self.assertRaises(ValueError):
            direct_motion(Personality(), activity="delete-files")


if __name__ == "__main__":
    unittest.main()
