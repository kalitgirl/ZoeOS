import tempfile
import unittest
from pathlib import Path
from zoeos_integration.conversation_memory import Memory, DAY, RECENT_TTL
from zoeos_integration.memory_controller import MemoryController


class StoreIntegrationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.now = 10*DAY
        self.memory = Memory(Path(temp.name)/"memory", clock=lambda:self.now)
        self.controller = MemoryController(self.memory)

    def test_both_roles_and_expiry(self):
        self.memory.record("What colour?", "I suggested purple.")
        result = self.controller.recall("purple")
        self.assertEqual(result["semantic_status"],"disabled")
        self.assertEqual(result["results"][0]["record"]["assistant"],"I suggested purple.")
        self.assertEqual(len(self.controller.timeline("purple")),1)
        self.now += RECENT_TTL+1
        self.assertEqual(self.controller.recall("purple")["results"],[])
        self.assertEqual(self.controller.timeline("purple"),[])

    def test_feedback_and_forget(self):
        self.memory.record("I prefer tea.", "Tea noted.")
        fact = self.memory.inventory()["facts"][0]
        self.controller.mark_importance(fact["id"],important=True)
        result = self.controller.recall("tea")
        row = next(x for x in result["results"] if x["kind"]=="fact")
        self.assertEqual(row["adjusted_importance"],fact["salience"]["score"]+5)
        self.assertTrue(self.controller.forget(fact["id"]))
        self.assertEqual(self.controller.recall("tea")["results"],[])

    def test_clear(self):
        self.memory.record("Hello","Hi")
        self.controller.clear()
        self.assertEqual(self.memory.inventory(),{"facts":[],"turns":[]})
