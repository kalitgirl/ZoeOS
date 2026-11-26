import unittest
from unittest.mock import Mock
from zoeos_integration.memory_importance_feedback import ImportanceFeedback


class FeedbackTests(unittest.TestCase):
    def setUp(self):
        self.memory = Mock()
        self.memory.inventory.return_value = {"facts":[{"id":"a"}]}
        self.feedback = ImportanceFeedback()

    def test_bounds(self):
        for _ in range(10):
            self.feedback.adjust(self.memory,"a",important=True)
        self.assertEqual(self.feedback.score(self.memory,"a",50),70)
        self.assertEqual(self.feedback.score(self.memory,"a",95),100)
        for _ in range(20):
            self.feedback.adjust(self.memory,"a",important=False)
        self.assertEqual(self.feedback.score(self.memory,"a",50),30)

    def test_deleted(self):
        self.feedback.adjust(self.memory,"a",important=True)
        self.memory.inventory.return_value = {"facts":[]}
        self.assertIsNone(self.feedback.score(self.memory,"a",50))
        with self.assertRaises(ValueError):
            self.feedback.adjust(self.memory,"a",important=True)

    def test_clear(self):
        self.feedback.adjust(self.memory,"a",important=True)
        self.feedback.clear()
        self.assertEqual(self.feedback.score(self.memory,"a",50),50)
