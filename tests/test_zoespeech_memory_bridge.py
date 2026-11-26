import unittest
from unittest.mock import Mock
from zoeos_integration.zoespeech_turn_state import State, TurnState
from zoeos_integration.zoespeech_memory_bridge import ConversationMemoryBridge


class MemoryBridgeTests(unittest.TestCase):
    def test_only_completed_current_turn_once(self):
        turn = TurnState()
        memory = Mock()
        memory.record.return_value = True
        bridge = ConversationMemoryBridge(memory, turn)
        g = turn.begin()
        self.assertFalse(bridge.record_completed(g, "hello", "hi"))
        for state in (State.CONFIRMING, State.THINKING, State.SPEAKING):
            turn.advance(g, state)
        self.assertTrue(bridge.record_completed(g, "hello", "hi"))
        self.assertFalse(bridge.record_completed(g, "hello", "hi"))
        memory.record.assert_called_once_with("hello", "hi")

    def test_cancelled_turn_not_recorded(self):
        turn = TurnState()
        memory = Mock()
        bridge = ConversationMemoryBridge(memory, turn)
        g = turn.begin()
        turn.cancel()
        self.assertFalse(bridge.record_completed(g, "hello", "hi"))
        memory.record.assert_not_called()
