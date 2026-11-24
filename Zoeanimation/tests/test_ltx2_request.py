import unittest
from Zoeanimation.adapters.ltx2.request import AnimationRequest


class AnimationRequestTests(unittest.TestCase):
    def test_defaults(self):
        self.assertEqual(AnimationRequest("Zoe waves").requested_frames, 120)

    def test_image_and_rig_metadata(self):
        request = AnimationRequest("Zoe walks", task="image_to_video",
                                   image_reference="reference.png",
                                   rig_reference="canonical-rig",
                                   audio_reference="voice.wav",
                                   fps=30, duration_seconds=8)
        self.assertEqual(request.requested_frames, 240)
        self.assertEqual(request.rig_reference, "canonical-rig")

    def test_invalid_inputs(self):
        for kwargs in ({"task": "unknown"}, {"task": "image_to_video"},
                       {"width": 0}, {"height": -1}, {"fps": True},
                       {"duration_seconds": float("nan")},
                       {"duration_seconds": float("inf")},
                       {"duration_seconds": 0}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                AnimationRequest("Zoe waves", **kwargs)

    def test_empty_prompt(self):
        with self.assertRaises(ValueError):
            AnimationRequest("  ")
