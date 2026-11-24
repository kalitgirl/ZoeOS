import tempfile
from pathlib import Path
import unittest
from zoeos_integration.conversation_memory import Memory, DAY, RECENT_TTL, LONG_TTL


class MemoryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/"memory"
        self.now=10*DAY
        self.m=Memory(self.root,clock=lambda:self.now)

    def advance(self,seconds):
        self.now+=seconds

    def test_both_roles_survive_restart_and_expire(self):
        self.m.record("What colour?", "I suggested purple.")
        other=Memory(self.root,clock=lambda:self.now)
        self.assertEqual(other.recent()[0]["assistant"],"I suggested purple.")
        self.assertEqual(other.recall("purple")["turns"][0]["user"],"What colour?")
        self.advance(RECENT_TTL+1)
        self.assertEqual(other.recent(),[])

    def test_repetition_promotes_only_after_distinct_time(self):
        for _ in range(5):
            self.m.record("I prefer purple.", "Noted.")
        self.assertEqual(self.m.inventory()["facts"][0]["count"],1)
        self.advance(601)
        self.m.record("I prefer purple.", "Noted.")
        self.advance(DAY)
        self.m.record("I prefer purple.", "Noted.")
        self.assertEqual(self.m.inventory()["facts"][0]["tier"],"long")
        self.advance(LONG_TTL+1)
        self.assertEqual(self.m.inventory()["facts"],[])

    def test_explicit_importance_and_pin(self):
        self.m.record("Remember that I prefer tea.", "Noted.")
        fact=self.m.inventory()["facts"][0]
        self.assertEqual(fact["tier"],"long")
        self.assertTrue(self.m.pin(fact["id"]))
        self.advance(400*DAY)
        self.assertEqual(self.m.inventory()["facts"][0]["tier"],"permanent")

    def test_auto_permanent_requires_opt_in_and_reinforcement(self):
        self.m.auto_permanent=True
        for _ in range(5):
            self.m.record("Remember that I prefer tea.", "Noted.")
            self.advance(DAY)
        self.assertEqual(self.m.inventory()["facts"][0]["tier"],"permanent")

    def test_assistant_claims_not_promoted(self):
        self.m.record("Hello", "I prefer blue.")
        self.assertEqual(self.m.inventory()["facts"],[])

    def test_forget_and_clear(self):
        self.m.record("I prefer tea.", "Tea noted.")
        fact=self.m.inventory()["facts"][0]
        self.assertTrue(self.m.forget(fact["id"]))
        self.assertEqual(self.m.inventory(),{"turns":[],"facts":[]})
        self.m.record("Hello","Hi")
        self.m.clear()
        self.assertEqual(Memory(self.root,clock=lambda:self.now).recent(),[])

    def test_secret_and_forget_requests_not_recorded(self):
        self.assertFalse(self.m.record("My password is example","OK"))
        self.assertFalse(self.m.record("Forget that I prefer tea","OK"))
        self.assertFalse(self.m.record("Hello","Your API key is example"))
        self.assertEqual(self.m.recent(),[])

    def test_private_permissions(self):
        self.m.record("Hello","Hi")
        self.assertEqual(self.root.stat().st_mode & 0o777,0o700)
        self.assertEqual(self.m.path.stat().st_mode & 0o777,0o600)


if __name__=="__main__":
    unittest.main()
