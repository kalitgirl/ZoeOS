import unittest
from unittest.mock import Mock
from zoeos_integration.memory_semantic_index import semantic_recall


class SemanticIndexTests(unittest.TestCase):
    def test_rank_and_threshold(self):
        memory = Mock()
        memory.inventory.return_value = {"facts": [
            {"id": "a", "text": "music"}, {"id": "b", "text": "weather"}], "turns": []}
        encoder = Mock()
        encoder.encode.side_effect = lambda text: [0,1] if text == "weather" else [1,0]
        results = semantic_recall(memory, encoder, "song")
        self.assertEqual([x["record"]["id"] for x in results], ["a"])

    def test_forgotten_excluded(self):
        memory = Mock()
        memory.inventory.side_effect = [{"facts": [{"id":"a","text":"music"}], "turns":[]},
                                        {"facts": [], "turns": []}]
        encoder = Mock()
        encoder.encode.return_value = [1,0]
        self.assertEqual(semantic_recall(memory, encoder, "song"), [])
