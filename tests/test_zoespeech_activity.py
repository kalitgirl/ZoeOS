import unittest
from zoeos_integration.activity_bus import ActivityBus
from zoeos_integration.zoespeech_turn_state import TurnState, State
from zoeos_integration.zoespeech_activity import ConversationActivity


class ConversationActivityTests(unittest.TestCase):
    def setUp(self):
        self.turn = TurnState()
        self.bus = ActivityBus()
        self.bridge = ConversationActivity(self.turn, self.bus)

    def test_full_turn_lifecycle(self):
        generation = self.bridge.begin(owner_authorized=True)
        self.assertIn("microphone", self.bus.snapshot()["active_sources"])
        self.assertTrue(self.bridge.advance(generation, State.CONFIRMING, owner_authorized=True))
        self.assertTrue(self.bridge.advance(generation, State.THINKING, owner_authorized=True))
        self.assertTrue(self.bridge.advance(generation, State.SPEAKING, owner_authorized=True))
        self.assertIn("speech_output", self.bus.snapshot()["active_sources"])
        self.assertTrue(self.bridge.advance(generation, State.IDLE, owner_authorized=True))
        self.assertTrue(self.bus.idle_confirmed())

    def test_cancel_releases_activity(self):
        self.bridge.begin(owner_authorized=True)
        self.assertTrue(self.bridge.cancel(owner_authorized=True))
        self.assertTrue(self.bus.idle_confirmed())

    def test_unauthorized_does_not_start(self):
        self.assertFalse(self.bridge.begin())
        self.assertEqual(self.turn.state, State.IDLE)

    def test_stale_generation_rejected(self):
        generation = self.bridge.begin(owner_authorized=True)
        self.bridge.cancel(owner_authorized=True)
        self.assertFalse(self.bridge.advance(generation, State.CONFIRMING, owner_authorized=True))
