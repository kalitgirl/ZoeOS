import unittest
from zoeos_integration.personality import Personality
from zoeos_integration.viewpoints import Evidence, Viewpoint
from zoeos_integration.character_mesh import build_character_mesh


class CharacterMeshTests(unittest.TestCase):
    def test_shared_state_shapes_multiple_outputs(self):
        personality = Personality()
        view = Viewpoint("open models")
        view.consider(Evidence("source", 1, 0.8, "transparency"))
        result = build_character_mesh(
            personality, viewpoint=view, recent_experience="Learned a useful approach",
            fictional_scene="struggling",
        )
        self.assertEqual(result.dialogue["viewpoint"]["topic"], "open models")
        self.assertEqual(result.voice["delivery"], "restless")
        self.assertEqual(result.animation["expression"], "restless")
        self.assertFalse(result.audit["tool_permissions_modified"])

    def test_invalid_scene_rejected(self):
        with self.assertRaises(ValueError):
            build_character_mesh(Personality(), fictional_scene="unknown")


if __name__ == "__main__":
    unittest.main()
