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

    def test_equivalent_preference_wording_merges(self):
        self.m.record("My favourite colour is purple.", "Noted.")
        self.advance(601)
        self.m.record("My favorite color is purple.", "Noted.")
        facts=self.m.inventory()["facts"]
        self.assertEqual(len(facts),1)
        self.assertEqual(facts[0]["count"],2)
        self.assertEqual(self.m.recall("What is my favourite colour?")["facts"][0]["text"],"My favorite color is purple.")

    def test_correction_supersedes_permanent_preference_without_inheriting_counts(self):
        self.m.record("Remember that my preferred language is French.", "Noted.")
        old=self.m.inventory()["facts"][0]
        self.m.pin(old["id"])
        self.advance(DAY)
        self.m.record("Actually, my preferred language is British English.", "Updated.")
        facts=self.m.inventory()["facts"]
        self.assertEqual(len(facts),1)
        self.assertEqual(facts[0]["text"],"my preferred language is British English.")
        self.assertEqual(facts[0]["count"],1)
        self.assertEqual(facts[0]["tier"],"candidate")
        self.assertNotEqual(facts[0]["id"],old["id"])

    def test_ambiguous_preferences_are_not_merged(self):
        self.m.record("I like tea.", "Noted.")
        self.m.record("I like coffee.", "Noted.")
        self.m.record("My favourite drink is tea or coffee.", "Noted.")
        self.assertEqual(len(self.m.inventory()["facts"]),3)

    def test_recall_and_export_cannot_reinforce_or_mutate_memory(self):
        self.m.record("My favourite colour is purple.", "Noted.")
        self.advance(601)
        for _ in range(10):
            result=self.m.recall("color")
            result["facts"][0]["days"].append(999)
            result["facts"][0]["count"]=100
        result=self.m.inventory()
        self.assertEqual(result["facts"][0]["count"],1)
        self.assertNotIn(999,result["facts"][0]["days"])

    def test_frequent_mentions_use_last_counted_time(self):
        self.m.record("I prefer tea.", "Noted.")
        for _ in range(6):
            self.advance(120)
            self.m.record("I prefer tea.", "Noted.")
        self.assertEqual(self.m.inventory()["facts"][0]["count"],2)

    def test_forget_equivalent_preference_variants(self):
        self.m.record("My favourite colour is purple.", "Noted.")
        self.m.record("My favorite color is purple.", "Noted.")
        fact=self.m.inventory()["facts"][0]
        self.assertTrue(self.m.forget(fact["id"]))
        self.assertEqual(self.m.inventory(),{"turns":[],"facts":[]})

    def test_contextual_goal_retention_and_promotion(self):
        self.m.record("My goal is to finish the rig.", "Noted.")
        fact=self.m.inventory()["facts"][0]
        self.assertEqual(fact["salience"]["kind"],"stated_goal")
        self.assertEqual(fact["salience"]["score"],70)
        self.assertEqual(fact["expires"],self.now+30*DAY)
        self.advance(8*DAY)
        self.m.record("My goal is to finish the rig.", "Noted.")
        fact=self.m.inventory()["facts"][0]
        self.assertEqual(fact["tier"],"long")
        self.assertEqual(fact["salience"]["score"],80)

    def test_milestone_is_reported_not_verified(self):
        self.m.record("I completed the rig.", "Congratulations.")
        fact=self.m.inventory()["facts"][0]
        self.assertEqual(fact["salience"]["kind"],"reported_milestone")
        self.assertFalse(fact["salience"]["verified"])

    def test_emotion_alone_does_not_create_durable_fact(self):
        self.m.record("I feel extremely excited!", "Glad to hear it.")
        self.m.record("My goal is to maybe finish tomorrow.", "Noted.")
        self.assertEqual(self.m.inventory()["facts"],[])

    def test_contextual_importance_cannot_auto_pin(self):
        self.m.auto_permanent=True
        for _ in range(8):
            self.m.record("This is important to me: finish the rig.", "Noted.")
            self.advance(DAY)
        fact=self.m.inventory()["facts"][0]
        self.assertEqual(fact["tier"],"long")
        self.assertEqual(fact["salience"]["score"],100)

    def test_contextual_recall_does_not_increase_score(self):
        self.m.record("I plan to practise coding.", "Noted.")
        before=self.m.inventory()["facts"][0]
        for _ in range(5):
            self.m.recall("coding")
        self.assertEqual(before,self.m.inventory()["facts"][0])

    def test_contextual_candidate_expires(self):
        self.m.record("I completed the rig.", "Noted.")
        self.advance(30*DAY+1)
        self.assertEqual(self.m.inventory()["facts"],[])


if __name__=="__main__":
    unittest.main()
