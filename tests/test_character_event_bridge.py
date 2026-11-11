import unittest
from zoeos_integration.personality import Personality
from zoeos_integration.character_event_bridge import MeshEvent, integrate


class CharacterEventBridgeTests(unittest.TestCase):
    def test_chronicles_and_verified_evolution_are_separate(self):
        result = integrate(Personality(), [
            MeshEvent("chronicles.recollection", "Remembered a conversation", "chronicle:1"),
            MeshEvent("evolution.verified_outcome", "Benchmark improved", "evolution:2", True),
            MeshEvent("evolution.verified_outcome", "Unverified claim", "evolution:3"),
            MeshEvent("conversation.reflection", "Be more patient", "conversation:4"),
        ])
        self.assertEqual(len(result.chronology), 1)
        self.assertEqual(len(result.evolution), 1)
        self.assertIn("patient", result.snapshot.dialogue["recent_experience"])
        self.assertFalse(result.snapshot.audit["tool_permissions_modified"])

    def test_unknown_event_fails_closed(self):
        with self.assertRaises(ValueError):
            integrate(Personality(), [MeshEvent("tool.execute", "run code", "x")])


if __name__ == "__main__":
    unittest.main()
