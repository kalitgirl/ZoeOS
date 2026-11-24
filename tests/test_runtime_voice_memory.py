import unittest
from unittest.mock import Mock
from zoeos_ui.runtime import ZoeVisualRuntime
from zoeos_integration.zoespeech_turn_state import State


class RuntimeVoiceMemoryTests(unittest.TestCase):
    def setUp(self):
        self.memory = Mock()
        self.runtime = ZoeVisualRuntime(memory=self.memory)
        self.generation = self.runtime.begin_voice_turn(owner_authorized=True)
        self.runtime.advance_voice_turn(self.generation, State.CONFIRMING, owner_authorized=True)
        self.runtime.advance_voice_turn(self.generation, State.THINKING, owner_authorized=True)
        self.runtime.advance_voice_turn(self.generation, State.SPEAKING, owner_authorized=True)

    def test_completion_records_once_and_closes(self):
        self.memory.record.return_value = True
        self.assertTrue(self.runtime.complete_voice_turn(self.generation,"hello","Hi",owner_authorized=True))
        self.memory.record.assert_called_once_with("hello","Hi")
        self.assertEqual(self.runtime.conversation_turn.state,State.IDLE)
        self.assertFalse(self.runtime.complete_voice_turn(self.generation,"hello","Hi",owner_authorized=True))

    def test_unauthorized_does_not_record(self):
        self.assertFalse(self.runtime.complete_voice_turn(self.generation,"hello","Hi"))
        self.memory.record.assert_not_called()

    def test_no_memory_store(self):
        runtime = ZoeVisualRuntime()
        self.assertFalse(runtime.complete_voice_turn(1,"hello","Hi",owner_authorized=True))
