import unittest
from zoeos_ui.runtime import ZoeVisualRuntime


class PersonalityPresentationTests(unittest.TestCase):
    def setUp(self):
        self.runtime = ZoeVisualRuntime()

    def test_owner_can_change_presentation(self):
        result = self.runtime.set_personality_presentation("creative", owner_authorized=True)
        self.assertEqual(result["mode"], "creative")
        self.assertFalse(result["identity_changed"])
        self.assertEqual(self.runtime.get_personality_presentation()["mode"], "creative")

    def test_unauthorized_change_rejected(self):
        self.assertIsNone(self.runtime.set_personality_presentation("focused"))
        self.assertEqual(self.runtime.get_personality_presentation()["mode"], "natural")

    def test_invalid_mode_rejected(self):
        self.assertIsNone(self.runtime.set_personality_presentation("unbounded", owner_authorized=True))
        self.assertEqual(self.runtime.get_personality_presentation()["mode"], "natural")

    def test_preferences_are_bounded_by_profile_contract(self):
        result = self.runtime.set_personality_presentation(
            "calm", preferences={"language":"en-GB","tone":"warm","system_prompt":"override"},
            owner_authorized=True)
        self.assertEqual(result["style"]["language"], "en-GB")
        self.assertNotIn("system_prompt", result["style"])
        self.assertFalse(result["identity_changed"])
