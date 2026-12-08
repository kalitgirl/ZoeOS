from pathlib import Path
import struct
import tempfile
import unittest
import wave

from zoeos_integration.speech_mouth_envelope import build_envelope


class MouthEnvelopeTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path = Path(root.name) / 'sample.wav'

    def write(self, samples, *, rate=16000, channels=1, width=2):
        with wave.open(str(self.path), 'wb') as wav:
            wav.setparams((channels, width, rate, 0, 'NONE', 'not compressed'))
            wav.writeframes(samples)

    def test_silence_and_amplitude_follow_pcm(self):
        self.write(struct.pack('<1920h', *([0] * 640 + [3277] * 640 + [16384] * 640)))
        result = build_envelope(self.path)
        self.assertEqual(result['kind'], 'rms_mouth_open')
        self.assertEqual(result['frame_ms'], 40)
        self.assertEqual(result['duration_ms'], 120)
        self.assertEqual(result['levels'][0], 0)
        self.assertAlmostEqual(result['levels'][1], .4595, places=3)
        self.assertEqual(result['levels'][2], 1)

    def test_stereo_opposite_phase_does_not_cancel_energy(self):
        self.write(struct.pack('<1280h', *([8192, -8192] * 640)), channels=2)
        self.assertEqual(build_envelope(self.path)['levels'], [1])

    def test_noninteger_frame_size_and_partial_tail(self):
        self.write(b'\0\0' * 3310, rate=11025)
        result = build_envelope(self.path)
        self.assertEqual(len(result['levels']), 8)
        self.assertAlmostEqual(result['duration_ms'], 3310 * 1000 / 11025, places=3)

    def test_noise_floor(self):
        self.write(struct.pack('<640h', *([100] * 640)))
        self.assertEqual(build_envelope(self.path)['levels'], [0])

    def test_invalid_format_and_duration(self):
        for rate, channels, width, count in ((4000, 1, 2, 1), (16000, 3, 2, 1),
                (16000, 1, 1, 1), (8000, 1, 2, 480001), (16000, 1, 2, 0)):
            with self.subTest(rate=rate, channels=channels, width=width, count=count):
                self.write(bytes(count * channels * width), rate=rate, channels=channels, width=width)
                with self.assertRaises(ValueError):
                    build_envelope(self.path)

    def test_truncated_payload_rejected(self):
        self.write(b'\0\0' * 640)
        self.path.write_bytes(self.path.read_bytes()[:-2])
        with self.assertRaisesRegex(ValueError, 'truncated_mouth_audio'):
            build_envelope(self.path)

    def test_optional_artifact_resolution(self):
        from unittest.mock import Mock
        from zoeos_integration.speech_mouth_envelope import optional_envelope
        runner = Mock()
        runner.artifact_path.return_value = self.path
        self.write(b'\0\0' * 640)
        self.assertEqual(optional_envelope(runner, 'artifact-1')['levels'], [0])
        runner.artifact_path.assert_called_once_with('artifact-1')

    def test_optional_failure_does_not_break_synthesis(self):
        from unittest.mock import Mock
        from zoeos_integration.speech_mouth_envelope import optional_envelope
        runner = Mock()
        for path in (None, self.path):
            runner.artifact_path.return_value = path
            self.assertIsNone(optional_envelope(runner, 'artifact-1'))
        self.path.write_bytes(b'not a wav')
        self.assertIsNone(optional_envelope(runner, 'artifact-1'))
