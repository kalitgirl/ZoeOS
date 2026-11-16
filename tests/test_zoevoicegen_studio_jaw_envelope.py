import math
import struct
import tempfile
import unittest
import wave
from pathlib import Path

from modules.ZoeVoiceGen.studio.jaw_envelope import jaw_envelope


class JawEnvelopeTests(unittest.TestCase):
    def fixture(self, path, amplitudes, rate=16000, channels=1, width=2):
        with wave.open(str(path), "wb") as out:
            out.setnchannels(channels)
            out.setsampwidth(width)
            out.setframerate(rate)
            for amplitude in amplitudes:
                count = round(rate * .02)
                samples = [int(amplitude * math.sin(2 * math.pi * 200 * i / rate))
                           for i in range(count)]
                if width == 2:
                    out.writeframes(b"".join(struct.pack("<h", sample) * channels for sample in samples))
                else:
                    out.writeframes(bytes([128]) * count * channels)

    def test_silence_and_speech_follow_final_pcm(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "final.wav"
            self.fixture(path, [0]*10 + [10000]*20 + [0]*10)
            result = jaw_envelope(path)
            self.assertEqual(result["schema"], "zoeos.jaw-envelope.v1")
            self.assertFalse(result["phoneme_alignment"])
            self.assertAlmostEqual(result["duration_seconds"], .8)
            self.assertEqual(len(result["values"]), 40)
            self.assertEqual(result["values"][:10], [0]*10)
            self.assertGreater(result["values"][15], .5)
            self.assertEqual(result["values"][30:], [0]*10)
            self.assertTrue(all(0 <= v <= .75 for v in result["values"]))

    def test_quiet_noise_stays_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "quiet.wav"
            self.fixture(path, [50]*10, channels=2)
            self.assertEqual(jaw_envelope(path)["values"], [0]*10)

    def test_unsupported_and_truncated_audio_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.wav"
            self.fixture(path, [0]*10, width=1)
            with self.assertRaisesRegex(ValueError, "unsupported_jaw_audio"):
                jaw_envelope(path)
            self.fixture(path, [10000]*10)
            path.write_bytes(path.read_bytes()[:-10])
            with self.assertRaisesRegex(ValueError, "truncated_jaw_audio"):
                jaw_envelope(path)

    def test_deterministic_stereo_and_short_final_frame(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "stereo.wav"
            self.fixture(path, [10000]*3, rate=44100, channels=2)
            with wave.open(str(path), "rb") as inp:
                raw = inp.readframes(inp.getnframes())
            with wave.open(str(path), "wb") as out:
                out.setparams((2, 2, 44100, 0, "NONE", "not compressed"))
                out.writeframes(raw[:-400])
            a = jaw_envelope(path)
            self.assertEqual(a, jaw_envelope(path))
            self.assertEqual(len(a["values"]), 3)
            self.assertLess(a["duration_seconds"], .06)

    def test_flat_converted_carrier_is_not_articulation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "flat.wav"
            self.fixture(path, [9000]*50)
            with self.assertRaisesRegex(ValueError, "jaw_audio_insufficient_dynamic_range"):
                jaw_envelope(path)
