"""Contract tests: no fabricated phonemes or timings without a real aligner."""
import copy
import hashlib
import struct
import tempfile
import unittest
import wave
from pathlib import Path

from modules.ZoeVoiceGen.studio.phoneme_contract import (
    SCHEMA, active_phoneme, validate_final_audio_alignment,
)


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "final.wav"
        with wave.open(str(self.path), "wb") as out:
            out.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            out.writeframes(struct.pack("<h", 0) * 16000)
        self.transcript = "Hello Zoe"
        self.data = dict(schema=SCHEMA, audio_sha256=hashlib.sha256(self.path.read_bytes()).hexdigest(),
                         transcript_sha256=hashlib.sha256(self.transcript.encode("utf-8")).hexdigest(), source="external_forced_aligner",
                         engine={"name": "example-aligner", "version": "1.0"}, segments=[
                             {"phoneme": "M", "start_seconds": 0.1, "end_seconds": 0.3, "confidence": 0.9},
                             {"phoneme": "AH0", "start_seconds": 0.4, "end_seconds": 0.7, "confidence": 0.8}])

    def tearDown(self):
        self.temp.cleanup()

    def test_exact_audio_and_gaps(self):
        result = validate_final_audio_alignment(self.data, self.path, self.transcript)
        self.assertEqual(active_phoneme(result, .2), "M")
        self.assertIsNone(active_phoneme(result, .35))
        self.assertEqual(active_phoneme(result, .4), "AH0")
        self.assertIsNone(active_phoneme(result, 1))
        self.assertFalse(result["accuracy_human_reviewed"])

    def test_audio_change_blocks(self):
        with self.path.open("ab") as out:
            out.write(b"changed")
        with self.assertRaisesRegex(ValueError, "audio_mismatch"):
            validate_final_audio_alignment(self.data, self.path, self.transcript)

    def test_wrong_transcript_blocks(self):
        with self.assertRaisesRegex(ValueError, "transcript_mismatch"):
            validate_final_audio_alignment(self.data, self.path, "Different text")

    def test_overlap_blocks(self):
        self.data["segments"][1]["start_seconds"] = .2
        with self.assertRaisesRegex(ValueError, "invalid_phoneme_alignment_segment"):
            validate_final_audio_alignment(self.data, self.path, self.transcript)

    def test_nan_and_bool_block(self):
        for value in (float("nan"), True, float("inf")):
            changed = copy.deepcopy(self.data)
            changed["segments"][0]["confidence"] = value
            with self.assertRaisesRegex(ValueError, "invalid_phoneme_alignment_segment"):
                validate_final_audio_alignment(changed, self.path, self.transcript)

    def test_unknown_phoneme_and_unaligned_labels_block(self):
        for label in ("PSEUDO", "AA9", "M1", ""):
            changed = copy.deepcopy(self.data)
            changed["segments"][0]["phoneme"] = label
            with self.assertRaisesRegex(ValueError, "invalid_phoneme_alignment_segment"):
                validate_final_audio_alignment(changed, self.path, self.transcript)

    def test_schema_requires_explicit_aligner(self):
        self.data["source"] = "amplitude_heuristic"
        with self.assertRaisesRegex(ValueError, "invalid_phoneme_alignment_schema"):
            validate_final_audio_alignment(self.data, self.path, self.transcript)

    def test_end_beyond_duration_blocks(self):
        self.data["segments"][1]["end_seconds"] = 1.1
        with self.assertRaisesRegex(ValueError, "invalid_phoneme_alignment_segment"):
            validate_final_audio_alignment(self.data, self.path, self.transcript)

    def test_unknown_confidence_is_preserved_not_invented(self):
        self.data["segments"][0]["confidence"] = None
        result = validate_final_audio_alignment(self.data, self.path, self.transcript)
        self.assertIsNone(result["segments"][0]["confidence"])


if __name__ == "__main__":
    unittest.main()
