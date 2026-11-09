import unittest
from zoeos_integration.canonical_identity import CanonicalIdentity, EmbodimentRequest, validate_embodiment


class CanonicalIdentityTests(unittest.TestCase):
    def setUp(self):
        self.avatar = "a" * 64
        self.voice = "b" * 64
        self.identity = CanonicalIdentity("zoe", self.avatar, self.voice, finalised=True)

    def test_allows_expression_and_voice_delivery_changes(self):
        result = validate_embodiment(self.identity, EmbodimentRequest(
            "zoe", self.avatar, self.voice, "smile", "wave", "gentle"))
        self.assertEqual(result["expression"], "smile")
        self.assertFalse(result["controller_execution"])

    def test_rejects_replacement_after_finalisation(self):
        with self.assertRaises(ValueError):
            validate_embodiment(self.identity, EmbodimentRequest(
                "zoe", "c" * 64, self.voice))

    def test_pre_finalisation_preview_remains_editable(self):
        identity = CanonicalIdentity("zoe", self.avatar, self.voice)
        result = validate_embodiment(identity, EmbodimentRequest(
            "zoe", "c" * 64, self.voice))
        self.assertFalse(result["identity_finalised"])


if __name__ == "__main__":
    unittest.main()
