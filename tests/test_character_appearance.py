import unittest
from zoeos_integration.character_appearance import BaseMorphology, CharacterAppearance, PermanentMark


class AppearanceTests(unittest.TestCase):
    def setUp(self):
        self.appearance = CharacterAppearance(BaseMorphology(
            175, "violet", "pink", ("face-shape-a",), ("body-proportions-a",)))

    def test_styling_does_not_change_natural_traits(self):
        self.appearance.set_style("hair_colour", "blue", authorised=True)
        self.assertEqual(self.appearance.base.natural_eye_colour, "violet")
        self.assertEqual(self.appearance.base.barefoot_height_cm, 175)

    def test_tattoo_removal_can_leave_scar(self):
        self.appearance.add_permanent_mark(PermanentMark(
            "t1", "tattoo", "forearm", "small star"), authorised=True)
        self.appearance.remove_mark("t1", scar_remains=True, authorised=True)
        mark = self.appearance.marks["t1"]
        self.assertFalse(mark.active)
        self.assertTrue(mark.residual_scar)

    def test_rejects_unapproved_changes(self):
        with self.assertRaises(PermissionError):
            self.appearance.set_style("makeup", "smoky")
        with self.assertRaises(ValueError):
            self.appearance.set_style("barefoot_height_cm", "200", authorised=True)


if __name__ == "__main__":
    unittest.main()
