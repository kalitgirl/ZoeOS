"""Unit tests for conservative final-speech dynamics restoration."""
import hashlib
import math
import struct
import tempfile
import unittest
import wave
from pathlib import Path

from modules.ZoeVoiceGen.studio.dynamics import restore_source_dynamics


def make(path, rate, amps, channels=1):
    with wave.open(str(path), 'wb') as out:
        out.setparams((channels, 2, rate, 0, 'NONE', 'not compressed'))
        for amplitude in amps:
            frames = round(rate * .02)
            data = bytearray()
            for i in range(frames):
                value = round(32767 * amplitude * math.sin(2 * math.pi * 200 * i / rate))
                data.extend(struct.pack('<h', value) * channels)
            out.writeframes(data)


class DynamicsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.source = self.root / 'source.wav'
        self.final = self.root / 'converted.wav'

    def tearDown(self):
        self.tmp.cleanup()

    def fixture(self):
        make(self.source, 22050, [0] * 20 + [.35] * 60 + [0] * 20)
        make(self.final, 44100, [.25] * 100)

    def test_flat_conversion_restores_pauses_without_touching_source(self):
        self.fixture()
        original = hashlib.sha256(self.source.read_bytes()).hexdigest()
        result = restore_source_dynamics(self.source, self.final)
        self.assertEqual(result, {'status': 'applied', 'method': 'source_envelope_attenuation_v1'})
        self.assertEqual(original, hashlib.sha256(self.source.read_bytes()).hexdigest())
        with wave.open(str(self.final), 'rb') as w:
            self.assertEqual((w.getframerate(), w.getnchannels(), w.getnframes()), (44100, 1, 88200))
            samples = struct.unpack('<' + str(w.getnframes()) + 'h', w.readframes(w.getnframes()))
        self.assertTrue(all(-32768 <= sample <= 32767 for sample in samples))
        self.assertEqual(max(abs(s) for s in samples[:int(.3 * 44100)]), 0)
        self.assertGreater(max(abs(s) for s in samples[int(.5 * 44100):int(1.5 * 44100)]), 5000)
        self.assertEqual(restore_source_dynamics(self.source, self.final)['status'], 'converted_already_dynamic')

    def test_different_duration_does_not_change_final_audio(self):
        self.fixture()
        make(self.final, 44100, [.25] * 90)
        original = self.final.read_bytes()
        self.assertEqual(restore_source_dynamics(self.source, self.final)['status'], 'timing_mismatch')
        self.assertEqual(original, self.final.read_bytes())

    def test_no_correction_if_source_lacks_pauses(self):
        self.fixture()
        make(self.source, 22050, [.3] * 100)
        original = self.final.read_bytes()
        self.assertEqual(restore_source_dynamics(self.source, self.final)['status'], 'source_insufficient_dynamics')
        self.assertEqual(original, self.final.read_bytes())

    def test_rejects_unsupported_audio_without_modification(self):
        self.fixture()
        self.source.write_bytes(b'not a wave')
        original = self.final.read_bytes()
        self.assertEqual(restore_source_dynamics(self.source, self.final)['status'], 'unsupported_audio')
        self.assertEqual(original, self.final.read_bytes())

    def test_stereo_conversion_supported(self):
        make(self.source, 16000, [0] * 20 + [.4] * 60 + [0] * 20, channels=2)
        make(self.final, 16000, [.25] * 100, channels=2)
        self.assertEqual(restore_source_dynamics(self.source, self.final)['status'], 'applied')
        with wave.open(str(self.final), 'rb') as w:
            self.assertEqual(w.getnchannels(), 2)
            self.assertEqual(w.getnframes(), 32000)


if __name__ == '__main__':
    unittest.main()
