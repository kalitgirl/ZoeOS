"""No live facial motion is authorised by these semantic intent tests."""
import hashlib
import math
import struct
import tempfile
import unittest
import wave
from pathlib import Path

from modules.ZoeVoiceGen.studio.mouth_intent import (
    INTENTS, PHONEME_TO_INTENT, build_mouth_intents, sample_mouth_intent,
)
from modules.ZoeVoiceGen.studio.phoneme_contract import SCHEMA, VOWELS, CONSONANTS


class MouthIntentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "final.wav"
        with wave.open(str(self.path), "wb") as wav:
            wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            wav.writeframes(struct.pack("<h", 0) * 16000)
        self.transcript = "Mom, why?"
        self.payload = {
            "schema": SCHEMA,
            "audio_sha256": hashlib.sha256(self.path.read_bytes()).hexdigest(),
            "transcript_sha256": hashlib.sha256(self.transcript.encode()).hexdigest(),
            "source": "external_forced_aligner",
            "engine": {"name": "test-only", "version": "1"},
            "segments": [
                {"phoneme": "M", "start_seconds": .1, "end_seconds": .3, "confidence": .9},
                {"phoneme": "AH0", "start_seconds": .4, "end_seconds": .7, "confidence": .9},
                {"phoneme": "W", "start_seconds": .7, "end_seconds": .8, "confidence": .2},
            ],
        }

    def tearDown(self):
        self.tmp.cleanup()

    def test_complete_14_semantic_classes_without_fabricating_artwork(self):
        self.assertEqual(len(INTENTS), 14)
        self.assertEqual(set(PHONEME_TO_INTENT), VOWELS | CONSONANTS | {"SIL"})
        self.assertEqual(set(PHONEME_TO_INTENT.values()), INTENTS)

    def test_bilabial_close_and_vowel_open_at_real_media_time(self):
        timeline = build_mouth_intents(self.payload, self.path, self.transcript)
        self.assertEqual(sample_mouth_intent(timeline, .2),
                         {"intent": "bilabial", "jaw_constraint": "closed", "phoneme": "M"})
        self.assertEqual(sample_mouth_intent(timeline, .5)["intent"], "open")
        self.assertEqual(sample_mouth_intent(timeline, .7)["intent"], "rest")
        self.assertEqual(sample_mouth_intent(timeline, .35)["intent"], "rest")
        self.assertEqual(sample_mouth_intent(timeline, 1)["intent"], "rest")

    def test_low_confidence_fails_closed_without_claiming_phoneme(self):
        timeline = build_mouth_intents(self.payload, self.path, self.transcript)
        self.assertIsNone(timeline["segments"][2]["phoneme"])
        self.assertFalse(timeline["segments"][2]["confidence_accepted"])
        self.assertEqual(timeline["segments"][2]["jaw_constraint"], "closed")

    def test_no_renderer_activation_or_verified_engine_claim(self):
        timeline = build_mouth_intents(self.payload, self.path, self.transcript)
        self.assertFalse(timeline["rig_activation_allowed"])
        self.assertFalse(timeline["mouth_shapes_painted"])
        self.assertFalse(timeline["aligner_execution_verified"])
        self.assertNotIn("ParamMouthOpenY", str(timeline))

    def test_modified_final_audio_rejected(self):
        self.path.write_bytes(self.path.read_bytes() + b"x")
        with self.assertRaisesRegex(ValueError, "audio_mismatch"):
            build_mouth_intents(self.payload, self.path, self.transcript)

    def test_changed_transcript_rejected(self):
        with self.assertRaisesRegex(ValueError, "transcript_mismatch"):
            build_mouth_intents(self.payload, self.path, "Not that text")

    def test_invalid_threshold_rejected(self):
        for threshold in (float("nan"), float("inf"), True, -0.01, 1.01):
            with self.assertRaisesRegex(ValueError, "confidence_threshold"):
                build_mouth_intents(self.payload, self.path, self.transcript,
                                    minimum_confidence=threshold)

    def test_nonfinite_and_negative_playback_time_neutral(self):
        timeline = build_mouth_intents(self.payload, self.path, self.transcript)
        for time in (float("nan"), float("inf"), -1, True):
            self.assertEqual(sample_mouth_intent(timeline, time)["intent"], "rest")

    def test_unknown_mfa_confidence_fails_closed(self):
        self.payload["segments"][0]["confidence"] = None
        timeline = build_mouth_intents(self.payload, self.path, self.transcript)
        self.assertEqual(sample_mouth_intent(timeline, .2)["intent"], "rest")
        self.assertFalse(timeline["segments"][0]["confidence_accepted"])


if __name__ == "__main__":
    unittest.main()
