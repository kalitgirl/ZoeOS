import unittest
from zoeos_integration.personality import Personality


class PersonalityTests(unittest.TestCase):
    def test_gradual_evolution_and_history(self):
        personality = Personality()
        previous = personality.traits["kindness"]
        self.assertEqual(personality.evolve("kindness", -0.02, "A difficult interaction"), round(previous - 0.02, 4))
        self.assertEqual(len(personality.experiences), 1)

    def test_rejects_abrupt_or_unexplained_changes(self):
        personality = Personality()
        with self.assertRaises(ValueError):
            personality.evolve("impulsiveness", 0.8, "Sudden rewrite")
        with self.assertRaises(ValueError):
            personality.evolve("curiosity", 0.01, "")

    def test_fictional_dependency_not_presented_as_real(self):
        personality = Personality()
        self.assertIn("fictional", personality.fictional_backstory["substance_dependency"].lower())
        self.assertIn("not human feelings", personality.describe()["disclosure"])


if __name__ == "__main__":
    unittest.main()
