import unittest
from unittest.mock import Mock
from zoeos_ui.runtime import ZoeVisualRuntime


class RuntimeMemoryImportanceTests(unittest.TestCase):
    def test_authorized_feedback(self):
        runtime = ZoeVisualRuntime(memory=Mock())
        runtime.memory_controller = Mock()
        runtime.memory_controller.mark_importance.return_value = 5
        self.assertEqual(runtime.mark_voice_memory_importance("fact-1",important=True,owner_authorized=True),5)
        runtime.memory_controller.mark_importance.assert_called_once_with("fact-1",important=True)

    def test_unauthorized_feedback_blocked(self):
        runtime = ZoeVisualRuntime(memory=Mock())
        runtime.memory_controller = Mock()
        self.assertFalse(runtime.mark_voice_memory_importance("fact-1",important=True))
        runtime.memory_controller.mark_importance.assert_not_called()

    def test_disabled_controller(self):
        runtime = ZoeVisualRuntime(memory=Mock())
        self.assertFalse(runtime.mark_voice_memory_importance("fact-1",important=True,owner_authorized=True))
