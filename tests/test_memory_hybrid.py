import unittest
from unittest.mock import Mock, patch
from zoeos_integration.memory_hybrid import hybrid_recall


class HybridTests(unittest.TestCase):
    def setUp(self):
        self.memory = Mock()
        self.a = {"id":"a","text":"music"}
        self.b = {"id":"b","text":"song"}
        self.memory.recall.return_value = {"facts":[self.a,self.b],"turns":[]}
        self.memory.inventory.return_value = self.memory.recall.return_value

    @patch("zoeos_integration.memory_hybrid.semantic_recall")
    def test_agreement(self, semantic):
        semantic.return_value = [{"kind":"fact","record":self.b,"score":0.9}]
        result = hybrid_recall(self.memory,"song",encoder=Mock())
        self.assertEqual(result["results"][0]["record"],self.b)
        self.assertEqual(result["semantic_status"],"used")

    @patch("zoeos_integration.memory_hybrid.semantic_recall")
    def test_fallback(self, semantic):
        semantic.side_effect = RuntimeError("offline")
        result = hybrid_recall(self.memory,"song",encoder=Mock())
        self.assertEqual(result["semantic_status"],"unavailable")
        self.assertEqual(result["results"][0]["record"],self.a)

    def test_deleted(self):
        self.memory.inventory.return_value = {"facts":[],"turns":[]}
        self.assertEqual(hybrid_recall(self.memory,"song")["results"],[])

    def test_changed_record_excluded(self):
        self.memory.inventory.return_value = {"facts":[{"id":"a","text":"weather"},self.b],"turns":[]}
        result = hybrid_recall(self.memory,"song")
        self.assertEqual([x["record"]["id"] for x in result["results"]],["b"])
