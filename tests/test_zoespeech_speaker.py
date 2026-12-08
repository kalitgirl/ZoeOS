import math
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

from zoeos_integration import zoespeech_speaker as speaker, transcription


class SpeakerTests(unittest.TestCase):
    def test_disabled_is_noop(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(speaker.configuration()["enabled"])
            self.assertIsNone(speaker.match(b""))

    def test_explicit_filter_fails_closed_without_reference(self):
        with patch.dict(os.environ, {"ZOEOS_SPEAKER_FILTER": "1"}, clear=True):
            self.assertFalse(speaker.configuration()["configured"])
            with self.assertRaisesRegex(RuntimeError, "speaker_filter_not_configured"):
                speaker.match(b"audio")

    def test_cosine_validation(self):
        self.assertAlmostEqual(speaker.cosine([1, 0], [1, 0]), 1)
        self.assertAlmostEqual(speaker.cosine([1, 0], [0, 1]), 0)
        self.assertAlmostEqual(speaker.cosine([1, 0], [-1, 0]), -1)
        for a, b in [([], []), ([0], [1]), ([1], [1,2]), ([math.nan], [1])]:
            with self.assertRaises(ValueError):
                speaker.cosine(a, b)

    def test_reference_pcm_contract(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ref.wav"
            def write(rate, seconds):
                with wave.open(str(path), "wb") as output:
                    output.setnchannels(1)
                    output.setsampwidth(2)
                    output.setframerate(rate)
                    output.writeframes(b"\0\0" * rate * seconds)
            write(16000, 5)
            self.assertEqual(len(speaker._reference(path)), 160000)
            write(16000, 1)
            with self.assertRaises(ValueError):
                speaker._reference(path)
            write(8000, 5)
            with self.assertRaises(ValueError):
                speaker._reference(path)

    def test_short_audio_and_status_mapping(self):
        with patch.object(speaker, "configuration", return_value={"enabled":True, "configured":True}):
            with self.assertRaisesRegex(RuntimeError, "speaker_audio_too_short"):
                speaker.match(b"\0\0")
        for reason, status in [("speaker_not_matched",422), ("speaker_audio_too_short",422),
                               ("speaker_filter_busy",409), ("speaker_filter_failed",503)]:
            error = transcription._local_error(RuntimeError(reason))
            self.assertEqual(error.status, status)
            self.assertEqual(error.code, reason)


if __name__ == "__main__":
    unittest.main()
