import unittest
from zoeos_integration.conversation_memory import words, recall_score, fact_key


class AssociationTests(unittest.TestCase):
    def test_related_vocabulary(self):
        self.assertEqual(recall_score(words("song"), words("music")), (0, 1))

    def test_direct_match_priority(self):
        self.assertGreater(recall_score(words("coding"), words("coding")),
                           recall_score(words("coding"), words("programming")))

    def test_unrelated(self):
        self.assertEqual(recall_score(words("music"), words("weather")), (0, 0))

    def test_retrieval_does_not_merge_facts(self):
        self.assertNotEqual(fact_key("I like music"), fact_key("I like songs"))
