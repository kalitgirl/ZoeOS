import unittest
from unittest.mock import Mock
from zoeos_ui.runtime import ZoeVisualRuntime, RuntimeMessage


class VoiceContextTests(unittest.TestCase):
    def test_owner_voice_context_includes_recall_and_history(self):
        memory = Mock()
        runtime = ZoeVisualRuntime(memory=memory)
        runtime.memory_controller = Mock()
        runtime.memory_controller.recall.return_value = {"results":[]}
        runtime._messages.append(RuntimeMessage("user","Earlier topic",0))
        result = runtime.voice_turn_context("related question", owner_authorized=True)
        self.assertEqual(result["history"][0]["content"],"Earlier topic")
        self.assertEqual(result["recalled_memory"],{"results":[]})

    def test_unauthorized_or_invalid_query(self):
        runtime = ZoeVisualRuntime(memory=Mock())
        self.assertIsNone(runtime.voice_turn_context("hello"))
        self.assertIsNone(runtime.voice_turn_context(" ",owner_authorized=True))

    def test_attachment_context_disables_voice_recall(self):
        runtime = ZoeVisualRuntime(memory=Mock())
        runtime._attachment_context_used = True
        self.assertIsNone(runtime.voice_turn_context("hello",owner_authorized=True))
