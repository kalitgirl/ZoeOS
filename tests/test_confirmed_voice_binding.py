import unittest
import test_voice_confirmation as previous
from zoeos_integration import voice_turn_lifecycle as life
from zoeos_integration.zoespeech_turn_state import State


class BindingTests(unittest.TestCase):
    def setUp(self):
        self.fixture = previous.ConfirmationTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.r = self.fixture.r
        self.g = self.fixture.g
        self.r.conversation_memory_bridge.record_completed.return_value = True

    def confirmed(self):
        receipt = self.fixture.stage()
        self.assertEqual(self.fixture.confirm(receipt), 'Hello Zoe')

    def claim(self, generation=None):
        return life.claim_confirmed(self.r, self.g if generation is None else generation,
                                    owner_authorized=True)

    def test_exact_claim_and_no_bypass(self):
        self.confirmed()
        self.assertFalse(life.advance(self.r, self.g, State.THINKING, owner_authorized=True))
        self.assertIsNone(life.claim_confirmed(self.r, self.g))
        self.assertIsNone(self.claim(True))
        self.assertEqual(self.claim(), 'Hello Zoe')
        self.assertIs(self.r.conversation_turn.state, State.THINKING)
        self.assertIsNone(self.claim())
        self.r.conversation_memory_bridge.record_completed.assert_not_called()

    def test_exact_memory_text_and_once(self):
        self.confirmed(); self.claim()
        self.assertTrue(life.advance(self.r, self.g, State.SPEAKING, owner_authorized=True))
        self.assertFalse(life.complete(self.r, self.g, 'Different text', 'reply', owner_authorized=True))
        self.r.conversation_memory_bridge.record_completed.assert_not_called()
        self.assertIs(self.r.conversation_turn.state, State.SPEAKING)
        self.assertTrue(life.complete(self.r, self.g, 'Hello Zoe', 'reply', owner_authorized=True))
        self.r.conversation_memory_bridge.record_completed.assert_called_once_with(self.g, 'Hello Zoe', 'reply')
        self.assertIsNone(self.r._confirmed_voice)
        self.assertFalse(life.complete(self.r, self.g, 'Hello Zoe', 'reply', owner_authorized=True))

    def test_cancel_clears_and_stale_claim_rejected(self):
        self.confirmed()
        life.cancel(self.r, owner_authorized=True)
        self.assertIsNone(self.r._confirmed_voice)
        new = life.begin(self.r, owner_authorized=True)
        self.assertIsNone(self.claim())
        self.assertIsNone(self.claim(new))
        self.r.conversation_memory_bridge.record_completed.assert_not_called()

    def test_failed_transition_clears_binding(self):
        self.confirmed()
        self.r.conversation_activity.bus.report.return_value = False
        self.assertIsNone(self.claim())
        self.assertIsNone(self.r._confirmed_voice)
        self.assertIs(self.r.conversation_turn.state, State.IDLE)

    def test_legacy_turn_unchanged(self):
        for state in (State.CONFIRMING, State.THINKING, State.SPEAKING):
            self.assertTrue(life.advance(self.r, self.g, state, owner_authorized=True))
        self.assertTrue(life.complete(self.r, self.g, 'legacy', 'reply', owner_authorized=True))
        self.r.conversation_memory_bridge.record_completed.assert_called_once_with(self.g, 'legacy', 'reply')
