import unittest
from unittest.mock import Mock
from zoeos_integration.memory_corrections import preview


class MemoryCorrectionTests(unittest.TestCase):
    def setUp(self):
        self.memory = Mock()
        self.memory.inventory.return_value = {"facts":[
            {"id":"fact-blue","text":"My favourite colour is blue","tier":"long"}
        ]}

    def test_explicit_correction_is_preview_only(self):
        result = preview(self.memory, "Actually, my favourite colour is purple")
        self.assertEqual(result["kind"], "explicit_preference_correction")
        self.assertEqual(result["slot"], "color")
        self.assertEqual(result["proposed"], "my favourite colour is purple")
        self.assertEqual(result["previous"][0]["id"], "fact-blue")
        self.assertTrue(result["requires_confirmation"])
        self.assertFalse(result["mutates_memory"])

    def test_no_silent_correction_for_ambiguous_statement(self):
        self.assertIsNone(preview(self.memory, "I sometimes like purple"))

    def test_no_correction_when_slot_has_no_previous_value(self):
        self.memory.inventory.return_value = {"facts":[]}
        self.assertIsNone(preview(self.memory, "Correction: my favourite colour is purple"))
