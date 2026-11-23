"""Service gate tests use a mocked MFA result, never pretrained models."""
import hashlib
import json
import struct
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from modules.ZoeVoiceGen.studio.service import Studio
from modules.ZoeVoiceGen.studio.provenance import build_conversion_record
from modules.ZoeVoiceGen.studio.phoneme_contract import SCHEMA, validate_final_audio_alignment


class Runner:
    def __init__(self, audio, provenance):
        self.audio = audio
        self.provenance = provenance

    def artifact_path(self, artifact_id):
        return self.audio

    def provenance_path(self, artifact_id):
        return self.provenance


class MFAServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.wav = self.root / 'final.wav'
        with wave.open(str(self.wav), 'wb') as out:
            out.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
            out.writeframes(struct.pack('<h', 0) * 16000)
        self.sidecar = self.root / 'provenance.json'
        self.runner = Runner(self.wav, self.sidecar)
        self.studio = Studio(Path(__file__).resolve().parents[1] / 'modules/ZoeVoiceGen',
                             self.root, self.runner)
        self.artifact_id = 'voice_' + 'a' * 32
        self.transcript = 'Hello Zoe'
        self.sha = hashlib.sha256(self.wav.read_bytes()).hexdigest()
        self.record = build_conversion_record(
            artifact_id=self.artifact_id, profile_id='b' * 32,
            checkpoint_sha256='c' * 64, source_sha256='d' * 64,
            output_sha256=self.sha, backend_config={
                'content_backend': 'mfcc', 'pitch_backend': 'pyin',
                'vocoder_backend': 'fallback'}, audio={'sample_rate': 16000})
        self.sidecar.write_text(json.dumps(self.record))
        self.alignment = validate_final_audio_alignment({
            'schema': SCHEMA, 'audio_sha256': self.sha,
            'transcript_sha256': hashlib.sha256(self.transcript.encode()).hexdigest(),
            'source': 'external_forced_aligner',
            'engine': {'name': 'Montreal Forced Aligner', 'version': '3.3.0'},
            'segments': [{'phoneme': 'M', 'start_seconds': .1,
                          'end_seconds': .3, 'confidence': None}]}, self.wav, self.transcript)

    def tearDown(self):
        self.studio.close()
        self.temp.cleanup()

    def run_alignment(self):
        return self.studio.align_final_speech(
            self.artifact_id, self.transcript, dictionary=self.root/'dictionary',
            acoustic_model=self.root/'model')

    def test_verified_final_artifact_produces_neutral_unreviewed_intents(self):
        with patch('modules.ZoeVoiceGen.studio.service.run_mfa_alignment', return_value=self.alignment) as mfa:
            result = self.run_alignment()
        mfa.assert_called_once()
        self.assertTrue(result['ok'])
        self.assertFalse(result['rig_activation_allowed'])
        self.assertFalse(result['human_reviewed'])
        self.assertEqual(result['mouth_intents']['segments'][0]['intent'], 'rest')
        self.assertFalse(result['mouth_intents']['segments'][0]['confidence_accepted'])
        self.assertEqual(result['alignment_diagnostics']['speech_phoneme_count'], 1)
        self.assertEqual(result['alignment_diagnostics']['speech_fraction'], .2)
        self.assertEqual(result['alignment_diagnostics']['unlabelled_fraction'], .8)
        self.assertFalse(result['alignment_diagnostics']['timing_accuracy_verified'])
        self.assertFalse(result['alignment_diagnostics']['rig_activation_allowed'])

    def test_missing_provenance_blocks_alignment(self):
        self.runner.provenance = None
        with patch('modules.ZoeVoiceGen.studio.service.run_mfa_alignment') as mfa:
            with self.assertRaisesRegex(ValueError, 'provenance_required'):
                self.run_alignment()
            mfa.assert_not_called()

    def test_corrupt_provenance_blocks_alignment(self):
        self.sidecar.write_text('[]')
        with patch('modules.ZoeVoiceGen.studio.service.run_mfa_alignment') as mfa:
            with self.assertRaisesRegex(ValueError, 'unverified_conversion_artifact'):
                self.run_alignment()
            mfa.assert_not_called()

    def test_changed_artifact_after_alignment_is_rejected(self):
        changed = dict(self.alignment, audio_sha256='f' * 64)
        with patch('modules.ZoeVoiceGen.studio.service.run_mfa_alignment', return_value=changed):
            with self.assertRaisesRegex(ValueError, 'conversion_artifact_changed'):
                self.run_alignment()

    def test_tampered_sidecar_blocks_alignment(self):
        self.record['output_sha256'] = 'f' * 64
        self.sidecar.write_text(json.dumps(self.record))
        with patch('modules.ZoeVoiceGen.studio.service.run_mfa_alignment') as mfa:
            with self.assertRaisesRegex(ValueError, 'unverified_conversion_artifact'):
                self.run_alignment()
            mfa.assert_not_called()


if __name__ == '__main__':
    unittest.main()
