"""Deterministic, dependency-free Zoe character continuity tests."""
import copy
import unittest

from zoeos_integration.character_continuity import (
    CharacterContinuity, ContinuityError,
)


class CharacterContinuityTests(unittest.TestCase):
    def test_locked_eye_colour_and_face_cannot_be_styled(self):
        zoe = CharacterContinuity()
        initial = zoe.export()
        for field in ("natural_eye_colour", "barefoot_height_cm",
                      "face_geometry", "body_proportions"):
            with self.assertRaises(ContinuityError):
                zoe.apply("appearance.set", {"field": field, "value": "different"})
        self.assertEqual(initial, zoe.export())
        self.assertEqual(zoe.state["dna"]["natural_eye_colour"], "violet")

    def test_owner_can_confirm_unknown_dna_only_once(self):
        zoe = CharacterContinuity()
        self.assertIsNone(zoe.state["dna"]["barefoot_height_cm"])
        with self.assertRaises(ContinuityError):
            zoe.apply("dna.confirm",
                      {"field": "barefoot_height_cm", "value": 173})
        zoe.apply("dna.confirm", {"field": "barefoot_height_cm", "value": 173},
                  owner_approved=True, source="owner")
        with self.assertRaises(ContinuityError):
            zoe.apply("dna.confirm", {"field": "barefoot_height_cm", "value": 174},
                      owner_approved=True)
        zoe.apply("dna.confirm",
                  {"field": "natural_hair_colour", "value": "owner-confirmed"},
                  owner_approved=True)
        self.assertEqual(zoe.state["dna"]["barefoot_height_cm"], 173.0)

    def test_changing_dye_does_not_change_natural_colour(self):
        zoe = CharacterContinuity()
        zoe.apply("appearance.set", {"field": "hair_colour", "value": "cobalt"})
        self.assertEqual(zoe.state["appearance"]["hair_colour"], "cobalt")
        self.assertIsNone(zoe.state["dna"]["natural_hair_colour"])

    def test_modifications_require_owner_confirmation_and_keep_history(self):
        zoe = CharacterContinuity()
        ink = {"id": "star_1", "kind": "tattoo", "location": "left wrist",
               "description": "small violet star"}
        with self.assertRaises(ContinuityError):
            zoe.apply("modification.add", ink)
        zoe.apply("modification.add", ink, owner_approved=True)
        with self.assertRaises(ContinuityError):
            zoe.apply("modification.remove",
                      {"id": "star_1", "removal_trace": None})
        zoe.apply("modification.remove",
                  {"id": "star_1", "removal_trace": "faint outline"},
                  owner_approved=True)
        record = zoe.state["modifications"]["star_1"]
        self.assertEqual(record["status"], "removed")
        self.assertEqual(record["removal_trace"], "faint outline")
        with self.assertRaises(ContinuityError):
            zoe.apply("modification.add", ink, owner_approved=True)
        self.assertEqual(len(zoe.chronicles), 2)

    def test_removed_modification_need_not_leave_scar(self):
        zoe = CharacterContinuity()
        zoe.apply("modification.add", {
            "id": "ear_1", "kind": "piercing", "location": "ear",
            "description": "earlobe piercing",
        }, owner_approved=True)
        zoe.apply("modification.remove",
                  {"id": "ear_1", "removal_trace": None}, owner_approved=True)
        self.assertIsNone(zoe.state["modifications"]["ear_1"]["removal_trace"])

    def test_experience_gradual_and_deduplicated(self):
        zoe = CharacterContinuity()
        original_dna = zoe.state["dna"]
        before = zoe.state["personality"]["playfulness"]
        zoe.apply("personality.experience", {
            "evidence_id": "trusted-event-0001", "trait": "playfulness", "signal": 1,
        }, source="trusted_host")
        self.assertAlmostEqual(zoe.state["personality"]["playfulness"], before + 0.02)
        with self.assertRaises(ContinuityError):
            zoe.apply("personality.experience", {
                "evidence_id": "trusted-event-0001",
                "trait": "playfulness", "signal": 1,
            })
        self.assertEqual(zoe.state["dna"], original_dna)
        self.assertEqual(len(zoe.chronicles), 1)

    def test_personality_motion_hints_use_existing_gaits(self):
        zoe = CharacterContinuity()
        self.assertEqual(zoe.semantic_motion_hints(energy=0.9)["preferred_gait"],
                         "walk")
        zoe.apply("personality.experience", {
            "evidence_id": "gesture-feedback-1", "trait": "playfulness", "signal": 1,
        })
        self.assertEqual(zoe.semantic_motion_hints(energy=0.9)["preferred_gait"],
                         "skip")
        self.assertEqual(
            zoe.semantic_motion_hints(energy=0.9, reduced_motion=True)
            ["preferred_gait"], "stroll",
        )

    def test_signature_body_language_and_voice_tone_evolve_without_identity_drift(self):
        zoe = CharacterContinuity()
        before = zoe.semantic_motion_hints(energy=0.6)
        self.assertIn("hair_tuck", before["signature_fidget_weights"])
        self.assertIn("weight_shift", before["signature_fidget_weights"])
        self.assertEqual(before["stance_style"], "relaxed_asymmetric")
        before_weight = before["signature_fidget_weights"]["boot_tap"]
        voice_identity = zoe.state["dna"]["identity_id"]
        zoe.apply("personality.experience", {
            "evidence_id": "gait-observation-1",
            "trait": "playfulness", "signal": 1,
        })
        after = zoe.semantic_motion_hints(energy=0.6)
        self.assertGreater(after["signature_fidget_weights"]["boot_tap"],
                           before_weight)
        self.assertGreater(after["speech_tone_hints"]["spontaneity"],
                           before["speech_tone_hints"]["spontaneity"])
        self.assertEqual(after["identity_id"], voice_identity)

    def test_export_round_trip_and_reject_tampering(self):
        zoe = CharacterContinuity()
        zoe.apply("appearance.set", {"field": "nails", "value": "purple"})
        zoe.apply("personality.experience", {
            "evidence_id": "test-1", "trait": "curiosity", "signal": -.5,
        })
        saved = zoe.export()
        restored = CharacterContinuity.from_export(saved)
        self.assertEqual(restored.export(), saved)
        changed = copy.deepcopy(saved)
        changed["events"][0]["payload"]["value"] = "yellow"
        with self.assertRaises(ContinuityError):
            CharacterContinuity.from_export(changed)
        changed = copy.deepcopy(saved)
        changed["state"]["dna"]["natural_eye_colour"] = "green"
        with self.assertRaises(ContinuityError):
            CharacterContinuity.from_export(changed)
        changed = copy.deepcopy(saved)
        changed["events"][1]["previous_hash"] = "0" * 64
        with self.assertRaises(ContinuityError):
            CharacterContinuity.from_export(changed)

    def test_state_exports_are_defensive_copies(self):
        zoe = CharacterContinuity()
        state = zoe.state
        state["dna"]["identity_id"] = "not zoe"
        state["personality"]["curiosity"] = 0
        self.assertEqual(zoe.state["dna"]["identity_id"], "zoe-canonical-adult-v1")
        self.assertNotEqual(zoe.state["personality"]["curiosity"], 0)

    def test_invalid_events_do_not_append(self):
        zoe = CharacterContinuity()
        operations = [
            ("appearance.set", {"field": "eye_colour", "value": "blue"}, False),
            ("appearance.set", {"field": [], "value": "blue"}, False),
            ("dna.confirm", {"field": [], "value": "blue"}, True),
            ("personality.experience", {
                "evidence_id": "other", "trait": [], "signal": 1,
            }, False),
            ("modification.remove", {"id": [], "removal_trace": None}, True),
            ("modification.add", {
                "id": "bad_mod", "kind": [], "location": "arm",
                "description": "mark",
            }, True),
            ("dna.confirm", {"field": "natural_eye_colour", "value": "blue"}, True),
            ("personality.experience", {
                "evidence_id": "x", "trait": "curiosity", "signal": 500,
            }, False),
            ("modification.add", {
                "id": "../escape", "kind": "tattoo", "location": "arm",
                "description": "mark",
            }, True),
        ]
        for kind, payload, approved in operations:
            with self.assertRaises(ContinuityError):
                zoe.apply(kind, payload, owner_approved=approved)
        self.assertEqual(zoe.export()["events"], [])


if __name__ == "__main__":
    unittest.main()
