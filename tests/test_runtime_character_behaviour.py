import unittest
from zoeos_ui.runtime import ZoeVisualRuntime


class RuntimeBehaviourTests(unittest.TestCase):
    def setUp(self):
        self.r = ZoeVisualRuntime()

    def step(self, **kwargs):
        return self.r.step_avatar_behaviour((0, 0), (100, 100), dt=.2, **kwargs)

    def test_requires_authorization(self):
        self.assertIsNone(self.r.report_avatar_attention("pointer", (10, 0)))
        self.assertIsNone(self.step())
        self.assertIsNone(self.r.reset_avatar_behaviour())
        self.assertNotIn("character_behaviour", self.r.avatar.current.metadata)

    def test_publishes_to_existing_avatar(self):
        avatar = self.r.avatar
        self.r.report_avatar_attention("owner_focus", (100, 0), owner_authorized=True)
        state = self.step(owner_authorized=True, activity="speaking",
                          left_closure=1, speech_active=True, mouth_opening=.5)
        self.assertIs(self.r.avatar, avatar)
        self.assertGreater(state["attention"]["gaze_x"], 0)
        self.assertEqual(state["eyes"]["left_closure"], 1)
        self.assertEqual(state["speech"]["opening"], .5)
        self.assertEqual(avatar.current.metadata["character_behaviour"], state)
        state["eyes"]["left_closure"] = 0
        self.assertEqual(avatar.current.metadata["character_behaviour"]["eyes"]["left_closure"], 1)

    def test_reset_preserves_legacy_metadata(self):
        self.r.set_avatar_blink(closed=True, owner_authorized=True)
        self.step(owner_authorized=True)
        self.r.reset_avatar_behaviour(owner_authorized=True)
        self.assertNotIn("character_behaviour", self.r.avatar.current.metadata)
        self.assertIn("blink", self.r.avatar.current.metadata)

    def test_invalid_step_does_not_publish(self):
        with self.assertRaises(ValueError):
            self.step(owner_authorized=True, mouth_opening=float("nan"))
        self.assertNotIn("character_behaviour", self.r.avatar.current.metadata)
