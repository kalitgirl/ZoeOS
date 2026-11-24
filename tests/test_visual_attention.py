import unittest
from zoeos_integration.visual_attention import VisualAttention


class VisualAttentionTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.attention = VisualAttention(clock=lambda: self.now)

    def test_interaction_beats_pointer(self):
        self.attention.report("pointer", (10, 20))
        self.attention.report("interaction", (30, 40))
        self.assertEqual(self.attention.select()["point"], (30, 40))

    def test_pointer_suppressed_during_conversation(self):
        self.attention.report("pointer", (10, 20))
        self.assertEqual(self.attention.select(activity="speaking")["kind"], "neutral")

    def test_expiry_falls_back(self):
        self.attention.report("task", (30, 40), ttl=1)
        self.attention.report("pointer", (10, 20), ttl=3)
        self.now = 1
        self.assertEqual(self.attention.select()["kind"], "pointer")
        self.now = 3
        self.assertIsNone(self.attention.select()["point"])

    def test_owner_focus_and_release(self):
        self.attention.report("task", (10, 20))
        self.attention.report("owner_focus", (0, 0))
        self.assertEqual(self.attention.select()["kind"], "owner_focus")
        self.attention.release("owner_focus")
        self.assertEqual(self.attention.select()["kind"], "task")

    def test_reduced_motion_and_unknown(self):
        self.attention.report("task", (10, 20))
        self.assertIsNone(self.attention.select(reduced_motion=True)["point"])
        self.assertIsNone(self.attention.select(activity="unknown")["point"])

    def test_invalid_inputs(self):
        for point in ((float("nan"), 0), (True, 1), (0,), (100001, 0)):
            with self.assertRaises(ValueError):
                self.attention.report("task", point)
        with self.assertRaises(ValueError):
            self.attention.report("task", (0, 0), ttl=16)
