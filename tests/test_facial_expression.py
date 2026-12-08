import unittest
from zoeos_integration.facial_expression import expression_cue, blink_cue


class FacialExpressionTests(unittest.TestCase):
    def test_expression_preserves_identity_art(self):
        cue = expression_cue("happy", intensity=0.8)
        self.assertEqual(cue.expression, "happy")
        self.assertTrue(cue.preserve_eyelashes)
        self.assertTrue(cue.preserve_eye_art)

    def test_viseme_mapping(self):
        self.assertEqual(expression_cue("neutral", viseme="M").viseme, "closed")
        self.assertEqual(expression_cue("neutral", viseme="A").viseme, "A")

    def test_blink_never_hides_eyelashes(self):
        cue = blink_cue(closed=True)
        self.assertEqual(cue["eye_openness"], 0.0)
        self.assertTrue(cue["preserve_eyelashes"])
        self.assertTrue(cue["preserve_eye_art"])

    def test_unknown_expression_rejected(self):
        with self.assertRaises(ValueError):
            expression_cue("identity_swap")

    def test_intensity_clamped(self):
        self.assertEqual(expression_cue("happy", intensity=4).smile, 0.75)
