import unittest
from zoeos_integration.zoespeech_turn_state import State, TurnState


class TurnStateTests(unittest.TestCase):
    def test_lifecycle(self):
        t = TurnState()
        g = t.begin()
        self.assertTrue(t.snapshot()["microphone_allowed"])
        for state in (State.CONFIRMING, State.THINKING, State.SPEAKING, State.IDLE):
            self.assertTrue(t.advance(g, state))
            self.assertFalse(t.snapshot()["microphone_allowed"])

    def test_no_confirmation_bypass(self):
        t = TurnState()
        self.assertFalse(t.advance(t.begin(), State.THINKING))

    def test_cancel_invalidates_old_events(self):
        t = TurnState()
        old = t.begin()
        t.cancel()
        new = t.begin()
        self.assertFalse(t.advance(old, State.CONFIRMING))
        self.assertTrue(t.advance(new, State.CONFIRMING))

    def test_duplicate_begin_rejected(self):
        t = TurnState()
        t.begin()
        with self.assertRaises(ValueError):
            t.begin()
