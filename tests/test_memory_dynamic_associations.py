import unittest
from unittest.mock import Mock
from zoeos_integration.memory_dynamic_associations import associations


class DynamicAssociationTests(unittest.TestCase):
    def test_repeated_connection(self):
        memory = Mock()
        memory.inventory.return_value = {"turns":[
            {"user":"Zoe coding", "assistant":"weather", "at":0},
            {"user":"Zoe coding", "assistant":"weather", "at":86400}]}
        self.assertEqual(associations(memory,"Zoe"),
                         [{"term":"coding","support":2,"source":"user_cooccurrence"}])

    def test_duplicate_same_day(self):
        memory = Mock()
        memory.inventory.return_value = {"turns":[
            {"user":"Zoe coding","at":0},{"user":"Zoe coding","at":60}]}
        self.assertEqual(associations(memory,"Zoe"),[])

    def test_removed_evidence(self):
        memory = Mock()
        memory.inventory.return_value = {"turns":[]}
        self.assertEqual(associations(memory,"Zoe"),[])
