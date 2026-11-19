import unittest
from modules.ZoeVoiceGen.studio.alignment_diagnostics import alignment_diagnostics


class AlignmentDiagnosticsTests(unittest.TestCase):
    def test_coverage_and_unknown_confidence_are_explicit(self):
        result = alignment_diagnostics({
            "duration_seconds": 1.0,
            "segments": [
                {"phoneme": "SIL", "start_seconds": 0, "end_seconds": .2, "confidence": None},
                {"phoneme": "AH0", "start_seconds": .3, "end_seconds": .7, "confidence": None},
            ],
        })
        self.assertEqual(result["speech_fraction"], .4)
        self.assertEqual(result["silence_fraction"], .2)
        self.assertEqual(result["unlabelled_fraction"], .4)
        self.assertEqual(result["labelled_fraction"], .6)
        self.assertFalse(result["confidence_available"])
        self.assertFalse(result["timing_accuracy_verified"])
        self.assertFalse(result["rig_activation_allowed"])

    def test_overlap_rejected(self):
        with self.assertRaisesRegex(ValueError, "invalid_alignment_intervals"):
            alignment_diagnostics({"duration_seconds": 1.0, "segments": [
                {"phoneme": "M", "start_seconds": .1, "end_seconds": .5, "confidence": None},
                {"phoneme": "AH0", "start_seconds": .4, "end_seconds": .8, "confidence": None},
            ]})

    def test_empty_alignment_not_mistaken_for_speech(self):
        result = alignment_diagnostics({"duration_seconds": 1.0, "segments": []})
        self.assertEqual(result["speech_phoneme_count"], 0)
        self.assertEqual(result["unlabelled_fraction"], 1)
        self.assertTrue(result["human_review_required"])
        self.assertFalse(result["confidence_available"])

    def test_nonfinite_or_boolean_intervals_are_rejected(self):
        for start, end in ((float("nan"), .5), (.1, float("inf")),
                           (True, .5), (.1, False)):
            with self.subTest(start=start, end=end):
                with self.assertRaisesRegex(ValueError, "invalid_alignment_intervals"):
                    alignment_diagnostics({"duration_seconds": 1.0, "segments": [
                        {"phoneme": "M", "start_seconds": start,
                         "end_seconds": end, "confidence": None},
                    ]})

    def test_boolean_duration_rejected(self):
        with self.assertRaisesRegex(ValueError, "invalid_alignment_duration"):
            alignment_diagnostics({"duration_seconds": True, "segments": []})


if __name__ == "__main__":
    unittest.main()
