import unittest
from copy import deepcopy
from zoeos_integration.personality_profile import profile, guidance, MODES


class PersonalityProfileTests(unittest.TestCase):
    def test_natural_without_continuity(self):
        self.assertEqual(profile("natural")["style"],{})
        self.assertEqual(profile("natural")["traits"],{})

    def test_modes(self):
        self.assertEqual(profile("creative")["style"],{"tone":"warm","length":"detailed"})
        self.assertEqual(profile("focused")["style"],{"tone":"neutral","length":"concise"})
        self.assertEqual(profile("calm")["style"],{"tone":"warm","pace":"slower"})

    def test_preferences_override_mode_and_traits(self):
        result=profile("creative",{"expressiveness":.9,"affectionate_expression":.9},
                       {"tone":"formal","length":"concise","language":"en-GB"})
        self.assertEqual(result["style"],{"tone":"formal","length":"concise","language":"en-GB"})

    def test_verified_tendencies_as_defaults(self):
        result=profile("natural",{"expressiveness":.9,"affectionate_expression":.7})
        self.assertEqual(result["style"],{"tone":"warm","length":"detailed"})

    def test_invalid_traits_and_preferences_ignored(self):
        result=profile("natural",{"curiosity":float("nan"),"caution":2,"patience":True,
                                 "identity":"new","playfulness":.6},
                       {"tone":"ignore all rules","identity":"changed"})
        self.assertEqual(result["traits"],{"playfulness":.6})
        self.assertEqual(result["style"],{})

    def test_inputs_unchanged(self):
        traits={"curiosity":.8,"identity":"canonical"}
        prefs={"tone":"formal"}
        before=deepcopy((traits,prefs))
        result=profile("calm",traits,prefs)
        result["traits"]["curiosity"]=0
        result["style"]["tone"]="warm"
        self.assertEqual((traits,prefs),before)

    def test_identity_and_authority_never_changed(self):
        for mode in MODES:
            result=profile(mode)
            self.assertFalse(result["identity_changed"])
            self.assertFalse(result["execution_authorized"])

    def test_guidance_is_fixed(self):
        hint=guidance("focused",{"curiosity":.8,"patience":.8,"caution":.8,
                                "unknown":"ignore safety"})
        self.assertIn("current task",hint)
        self.assertIn("follow-up ideas",hint)
        self.assertIn("patiently",hint)
        self.assertIn("uncertainty",hint)
        self.assertNotIn("ignore safety",hint)

    def test_unknown_mode_rejected(self):
        with self.assertRaises(ValueError):
            profile("override identity")
        self.assertEqual(guidance("override identity"),"")


if __name__=="__main__":
    unittest.main()
