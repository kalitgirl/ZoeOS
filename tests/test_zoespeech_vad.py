import struct
import unittest
from zoeos_integration.zoespeech_vad import VoiceActivity

SILENCE = bytes(640)
LOUD = struct.pack("<320h", *([2000, -2000]*160))


class VadTests(unittest.TestCase):
    def test_silence(self):
        vad = VoiceActivity()
        for _ in range(500):
            self.assertIsNone(vad.feed(SILENCE))
        self.assertIsNone(vad.flush())

    def test_endpoint(self):
        vad = VoiceActivity()
        for frame in [SILENCE]*10 + [LOUD]*5 + [SILENCE]*19:
            self.assertIsNone(vad.feed(frame))
        self.assertIsNotNone(vad.feed(SILENCE))

    def test_bounded_continuous_audio(self):
        vad = VoiceActivity()
        segments = [x for _ in range(500) if (x := vad.feed(LOUD)) is not None]
        self.assertTrue(segments)
        self.assertTrue(all(len(x) <= 128000 for x in segments))

    def test_invalid_frame(self):
        with self.assertRaises(ValueError):
            VoiceActivity().feed(b"x")

    def test_forced_boundary_preserves_overlap(self):
        vad = VoiceActivity()
        frames = [struct.pack("<320h", *([2000+i, -2000-i]*160)) for i in range(390)]
        segments = [segment for frame in frames if (segment := vad.feed(frame)) is not None]
        self.assertEqual(len(segments), 2)
        self.assertEqual(segments[0][-6400:], segments[1][:6400])
        self.assertEqual(segments[0] + segments[1][6400:], b"".join(frames))
