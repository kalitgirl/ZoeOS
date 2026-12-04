import unittest
from zoeos_integration.expression_controller import ExpressionController


class ExpressionControllerTests(unittest.TestCase):
    def test_transition_and_decay(self):
        c = ExpressionController()
        a = c.step(activity="listening", dt=.1)
        b = c.step(activity="listening", dt=.1)
        self.assertGreater(b["brow_raise"], a["brow_raise"])
        self.assertLess(c.step(dt=.1)["brow_raise"], b["brow_raise"])

    def test_frame_rate_independence(self):
        a, b = ExpressionController(), ExpressionController()
        x = a.step(expression="happy", dt=.6)
        for _ in range(6):
            y = b.step(expression="happy", dt=.1)
        self.assertAlmostEqual(x["smile"], y["smile"])

    def test_personality_bounds(self):
        a = ExpressionController().step(expression="happy", traits={"expressiveness": 1}, dt=1)
        b = ExpressionController().step(expression="happy", mode="focused", traits={"expressiveness": 1}, dt=1)
        self.assertGreater(a["smile"], b["smile"])
        self.assertLessEqual(a["smile"], .75)

    def test_channels_not_owned(self):
        p = ExpressionController().step(activity="speaking", expression="happy", dt=1)
        for key in ("eye_openness", "viseme", "mouth_opening", "gaze_x", "neck_scale"):
            self.assertNotIn(key, p)
        self.assertTrue(p["preserve_eyelashes"])
        self.assertFalse(p["identity_changed"])
        self.assertFalse(p["execution_authorized"])

    def test_neutral_reset(self):
        c = ExpressionController()
        c.step(expression="happy", dt=1)
        self.assertEqual(c.step(reduced_motion=True)["smile"], 0)
        c.step(expression="happy", dt=1)
        self.assertEqual(c.step(activity="unknown")["smile"], 0)

    def test_invalid_inputs(self):
        c = ExpressionController()
        for dt in (True, -1, float("nan"), float("inf"), 2):
            with self.assertRaises(ValueError):
                c.step(dt=dt)
        with self.assertRaises(ValueError):
            c.step(expression="invented")
        with self.assertRaises(ValueError):
            c.step(reduced_motion=1)
