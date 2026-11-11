import unittest
from zoeos_integration.canonical_identity import CanonicalIdentity
from zoeos_integration.character_mesh import build_character_mesh
from zoeos_integration.personality import Personality
from zoeos_integration.embodiment_adapter import prepare_controller_commands


class EmbodimentAdapterTests(unittest.TestCase):
    def test_mesh_drives_locked_character(self):
        identity = CanonicalIdentity("zoe", "a" * 64, "b" * 64, True)
        mesh = build_character_mesh(Personality(), fictional_scene="struggling")
        command = prepare_controller_commands(identity, mesh, avatar_asset_sha256="a" * 64,
                                              voice_asset_sha256="b" * 64)
        self.assertEqual(command["avatar"]["expression"], "restless")
        self.assertEqual(command["voice"]["delivery"], "restless")
        self.assertFalse(command["execution_authorised"])

    def test_replacement_is_rejected(self):
        identity = CanonicalIdentity("zoe", "a" * 64, "b" * 64, True)
        with self.assertRaises(ValueError):
            prepare_controller_commands(identity, build_character_mesh(Personality()),
                                        avatar_asset_sha256="c" * 64,
                                        voice_asset_sha256="b" * 64)


if __name__ == "__main__":
    unittest.main()
