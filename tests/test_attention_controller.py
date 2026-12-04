import unittest
from zoeos_integration.attention_controller import AttentionController


class AttentionControllerTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.c = AttentionController(clock=lambda: self.now)

    def step(self, **kwargs):
        return self.c.step((0, 0), (100, 100), dt=.12, **kwargs)

    def test_priority_and_conversation(self):
        self.c.report("pointer", (100, 0))
        self.assertGreater(self.step()["gaze_x"], 0)
        self.c.report("conversation_text", (-100, 0))
        p = self.step(activity="speaking")
        self.assertEqual(p["attention_kind"], "conversation_text")
        self.assertLess(p["gaze_x"], 0)

    def test_expiry_and_neutral_return(self):
        self.c.report("task", (100, 0), ttl=1)
        a = self.step()["gaze_x"]
        self.now = 1
        p = self.step()
        self.assertEqual(p["attention_kind"], "neutral")
        self.assertGreater(p["gaze_x"], 0)
        self.assertLess(p["gaze_x"], a)

    def test_reduced_motion_and_reset(self):
        self.c.report("owner_focus", (100, 100))
        p = self.step()
        self.assertTrue(p["preserve_eyelashes"])
        self.assertEqual(p["neck_scale"], 1)
        self.assertEqual(self.step(reduced_motion=True)["gaze_x"], 0)
        self.c.reset()
        self.assertEqual(self.step()["attention_kind"], "neutral")

    def test_unknown_activity(self):
        self.c.report("task", (100, 0))
        self.step()
        self.assertEqual(self.step(activity="unknown")["head_yaw_degrees"], 0)

    def test_release(self):
        self.c.report("task", (100, 0))
        self.c.report("owner_focus", (-100, 0))
        self.c.release("owner_focus")
        self.assertEqual(self.step()["attention_kind"], "task")
