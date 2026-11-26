import unittest
from unittest.mock import Mock
from zoeos_integration.memory_controller import MemoryController


class ControllerTests(unittest.TestCase):
    def test_lexical_recall(self):
        memory = Mock()
        memory.inventory.return_value = {"facts":[],"turns":[]}
        memory.recall.return_value = memory.inventory.return_value
        result = MemoryController(memory).recall("coding")
        self.assertEqual(result["semantic_status"],"disabled")
        self.assertEqual(result["results"],[])
        self.assertEqual(result["associations"],[])

    def test_forget_clears_cache(self):
        memory = Mock()
        encoder = Mock()
        encoder.encode.return_value = [1,0]
        controller = MemoryController(memory, encoder)
        controller.encoder.encode("old")
        controller.forget("a")
        memory.forget.assert_called_once_with("a")
        self.assertEqual(controller.encoder.stats()["entries"],0)

    def test_clear_failure_clears_cache(self):
        memory = Mock()
        memory.clear.side_effect = RuntimeError("storage")
        encoder = Mock()
        encoder.encode.return_value = [1,0]
        controller = MemoryController(memory, encoder)
        controller.encoder.encode("old")
        with self.assertRaises(RuntimeError):
            controller.clear()
        self.assertEqual(controller.encoder.stats()["entries"],0)
