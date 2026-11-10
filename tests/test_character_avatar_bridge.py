"""Character personality signals travel through the existing semantic avatar."""
import unittest

from zoeos_integration.avatar_activity import AvatarActivityController
from zoeos_integration.character_continuity import CharacterContinuity


class CharacterAvatarBridgeTests(unittest.TestCase):
    def test_default_controller_contract_unchanged_without_opt_in(self):
        avatar = AvatarActivityController()
        self.assertEqual(avatar.current.metadata, {})
        self.assertEqual(avatar.on_event("hair_tuck").gesture, "hair_play")
        self.assertEqual(avatar.on_event("wave").gesture, "wave")

    def test_personality_hints_are_metadata_not_new_controller(self):
        zoe = CharacterContinuity()
        avatar = AvatarActivityController(zoe)
        initial = avatar.current.to_dict()["metadata"]["character_continuity"]
        self.assertEqual(initial["identity_id"], "zoe-canonical-adult-v1")
        self.assertIn("signature_fidget_weights", initial)
        self.assertEqual(avatar.on_event("weight_shift").gesture, "weight_shift")

        zoe.apply("personality.experience", {
            "evidence_id": "bridge-observation-1",
            "trait": "playfulness", "signal": 1,
        })
        avatar.set_character_context(energy=0.9)
        changed = avatar.current.metadata["character_continuity"]
        self.assertEqual(changed["preferred_gait"], "skip")
        self.assertGreater(
            changed["signature_fidget_weights"]["boot_tap"],
            initial["signature_fidget_weights"]["boot_tap"],
        )
        self.assertEqual(avatar.current.gesture, "weight_shift")

    def test_accessibility_hints_propagate_without_moving_avatar(self):
        zoe = CharacterContinuity()
        avatar = AvatarActivityController()
        avatar.attach_character_continuity(zoe)
        anchor_before = avatar.current.anchor
        avatar.set_character_context(energy=0.99, reduced_motion=True)
        hints = avatar.current.metadata["character_continuity"]
        self.assertTrue(hints["reduced_motion"])
        self.assertEqual(anchor_before, avatar.current.anchor)
        self.assertFalse(avatar.current.speaking)

    def test_unrecognized_controller_continuity_is_rejected(self):
        avatar = AvatarActivityController()
        with self.assertRaises(TypeError):
            avatar.attach_character_continuity(object())


if __name__ == "__main__":
    unittest.main()
