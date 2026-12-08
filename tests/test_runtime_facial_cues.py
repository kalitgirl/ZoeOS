import unittest
from zoeos_ui.runtime import ZoeVisualRuntime


class RuntimeFacialCueTests(unittest.TestCase):
    def setUp(self):
        self.runtime = ZoeVisualRuntime()

    def test_expression_updates_existing_avatar_metadata(self):
        avatar = self.runtime.avatar
        cue = self.runtime.apply_facial_expression("happy", intensity=0.8, owner_authorized=True)
        self.assertIs(self.runtime.avatar, avatar)
        self.assertEqual(self.runtime.avatar.current.emotion, "happy")
        self.assertTrue(cue.preserve_eyelashes)
        self.assertIn("facial_cues", self.runtime.avatar.current.metadata)

    def test_blink_preserves_eyelashes(self):
        cue = self.runtime.set_avatar_blink(closed=True, owner_authorized=True)
        self.assertTrue(cue["preserve_eyelashes"])
        self.assertTrue(cue["preserve_eye_art"])

    def test_unauthorized_rejected(self):
        self.assertIsNone(self.runtime.apply_facial_expression("happy"))
        self.assertIsNone(self.runtime.set_avatar_blink(closed=True))

    def test_unknown_expression_rejected(self):
        with self.assertRaises(ValueError):
            self.runtime.apply_facial_expression("unknown", owner_authorized=True)
