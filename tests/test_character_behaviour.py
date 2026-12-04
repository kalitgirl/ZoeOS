import unittest
from zoeos_integration.character_behaviour import CharacterBehaviour


class BehaviourTests(unittest.TestCase):
    def setUp(self):
        self.c = CharacterBehaviour(clock=lambda: 0)

    def step(self, **kwargs):
        return self.c.step((0, 0), (100, 100), dt=.2, **kwargs)

    def test_simultaneous_channels(self):
        self.c.attention.report("conversation_text", (100, 0))
        p = self.step(activity="speaking", expression="happy", left_closure=1,
                      right_closure=.4, speech_active=True, mouth_opening=.7)
        self.assertGreater(p["attention"]["gaze_x"], 0)
        self.assertGreater(p["expression"]["smile"], 0)
        self.assertEqual(p["eyes"], {"left_closure": 1, "right_closure": .4})
        self.assertEqual(p["speech"]["opening"], .7)
        self.assertTrue(p["preserve_eyelashes"])
        self.assertEqual(p["neck_scale"], 1)

    def test_speech_stop_preserves_blink(self):
        p = self.step(left_closure=1, mouth_opening=.9)
        self.assertEqual(p["speech"]["opening"], 0)
        self.assertEqual(p["eyes"]["left_closure"], 1)

    def test_reduced_motion_preserves_speech(self):
        p = self.step(reduced_motion=True, left_closure=1, speech_active=True,
                      mouth_opening=.5, expression="happy")
        self.assertEqual(p["eyes"]["left_closure"], 0)
        self.assertEqual(p["expression"]["smile"], 0)
        self.assertEqual(p["speech"]["opening"], .5)

    def test_unknown_activity_neutral(self):
        p = self.step(activity="unknown", speech_active=True, mouth_opening=1)
        self.assertEqual(p["speech"]["opening"], 0)
        self.assertEqual(p["attention"]["gaze_x"], 0)

    def test_invalid_channels_do_not_advance(self):
        self.c.attention.report("task", (100, 0))
        for value in (True, float("nan"), -1, 2):
            with self.assertRaises(ValueError):
                self.step(left_closure=value)
        self.assertEqual(self.c.attention.tracker.gaze, (0, 0))

    def test_reset(self):
        self.c.attention.report("task", (100, 0))
        self.step(expression="happy")
        self.c.reset()
        p = self.step()
        self.assertEqual(p["attention"]["attention_kind"], "neutral")
        self.assertEqual(p["expression"]["smile"], 0)
