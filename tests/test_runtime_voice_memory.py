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

    def test_clear_invalidates_active_voice_generation(self):
        self.assertTrue(self.runtime.chat("/memory clear CONFIRM",owner_authorized=True)["ok"])
        self.memory.clear.assert_called_once()
        self.assertFalse(self.runtime.complete_voice_turn(self.generation,"hello","Hi",owner_authorized=True))
        self.memory.record.assert_not_called()
        self.assertEqual(self.runtime.conversation_turn.state,State.IDLE)

    def test_forget_invalidates_active_voice_generation(self):
        self.memory.forget.return_value = True
        self.assertTrue(self.runtime.chat("/memory forget " + "a"*32,owner_authorized=True)["ok"])
        self.memory.forget.assert_called_once_with("a"*32)
        self.assertFalse(self.runtime.complete_voice_turn(self.generation,"hello","Hi",owner_authorized=True))
        self.memory.record.assert_not_called()
        self.assertEqual(self.runtime.conversation_turn.state,State.IDLE)

    def test_failed_clear_preserves_active_generation(self):
        self.memory.clear.side_effect = OSError("disk")
        self.assertFalse(self.runtime.chat("/memory clear CONFIRM",owner_authorized=True)["ok"])
        self.assertEqual(self.runtime.conversation_turn.state,State.SPEAKING)
        self.assertEqual(self.runtime.conversation_turn.generation,self.generation)
