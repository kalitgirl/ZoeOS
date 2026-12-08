import unittest
from unittest.mock import Mock
from zoeos_integration.memory_timeline import timeline


class TimelineTests(unittest.TestCase):
    def setUp(self):
        self.memory = Mock()
        self.memory.inventory.return_value = {"turns":[
            {"id":"b","at":200,"user":"continue","assistant":"coding"},
            {"id":"a","at":100,"user":"coding","assistant":"start"}]}

    def test_order(self):
        self.assertEqual([r["id"] for r in timeline(self.memory,"coding")],["a","b"])
        self.assertEqual([r["id"] for r in timeline(self.memory,newest_first=True)],["b","a"])

    def test_bounds(self):
        self.assertEqual([r["id"] for r in timeline(self.memory,since=100,until=200)],["a"])

    def test_invalid_bounds(self):
        with self.assertRaises(ValueError):
            timeline(self.memory,since=200,until=100)

    def test_forgotten(self):
        self.memory.inventory.return_value = {"turns":[]}
        self.assertEqual(timeline(self.memory),[])
