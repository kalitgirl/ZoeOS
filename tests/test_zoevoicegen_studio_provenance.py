"""Provenance integrity and real Studio export integration, without model weights."""
from __future__ import annotations
import copy
import hashlib
import importlib.util
import json
import math
import struct
import wave
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
NAME = 'modules.ZoeVoiceGen.studio.provenance'
AVAILABLE = importlib.util.find_spec(NAME) is not None
if AVAILABLE:
    from modules.ZoeVoiceGen.studio.provenance import build_conversion_record, verify_record
from modules.ZoeVoiceGen.studio.service import Studio
from modules.ZoeVoiceGen.studio.store import digest


class ImplementationTests(unittest.TestCase):
    def test_provenance_implementation_exists(self):
        self.assertTrue(AVAILABLE, 'Versioned provenance builder and verifier required')


@unittest.skipUnless(AVAILABLE, 'Provenance implementation missing')
class ProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.root = Path(self.temp.name)
        self.output = self.root/'output.wav'; self.output.write_bytes(b'test-output')
        self.kw = dict(artifact_id='voice_'+'a'*32, profile_id='b'*32,
                       checkpoint_sha256='c'*64, source_sha256='d'*64,
                       output_sha256=digest(self.output),
                       backend_config={'content_backend':'mfcc','pitch_backend':'pyin','vocoder_backend':'fallback'},
                       audio={'seconds':1., 'sample_rate':44100, 'channels':1},
                       authorisation_record_id='e'*32)

    def tearDown(self): self.temp.cleanup()

    def test_verified_binding_does_not_claim_authenticity(self):
        record = build_conversion_record(**self.kw)
        result = verify_record(record, self.output)
        self.assertTrue(result['ok']); self.assertFalse(result['authenticity_verified'])
        self.assertFalse(result['signature_verified'])
        self.assertEqual(record['schema'], 'zoevoicegen.provenance.v1')
        self.assertEqual(record['project_version'], '1.3')
        self.assertFalse(record['synthetic_marking_applied'])
        self.assertFalse(record['evidence']['signed'])
        self.assertFalse(record['evidence']['c2pa_embedded'])

    def test_optional_dynamics_processing_is_verified_and_legacy_compatible(self):
        original = build_conversion_record(**self.kw)
        self.assertTrue(verify_record(original, self.output)['ok'])
        self.assertNotIn('postprocessing', original)
        corrected = build_conversion_record(**self.kw, postprocessing='source_envelope_attenuation_v1')
        self.assertTrue(verify_record(corrected, self.output)['ok'])
        self.assertEqual(corrected['postprocessing']['purpose'], 'speech_dynamics_only')
        self.assertFalse(corrected['postprocessing']['phoneme_alignment'])
        with self.assertRaisesRegex(ValueError, 'invalid_postprocessing_method'):
            build_conversion_record(**self.kw, postprocessing='unverified_lip_sync')
        corrected['postprocessing'] = ['invalid']
        self.assertFalse(verify_record(corrected, self.output)['ok'])

    def test_output_tampering_detected(self):
        record = build_conversion_record(**self.kw); self.output.write_bytes(b'altered')
        self.assertEqual(verify_record(record, self.output)['reason'], 'output_hash_mismatch')

    def test_record_tampering_detected(self):
        record = build_conversion_record(**self.kw); record['profile_id'] = 'f'*32
        self.assertEqual(verify_record(record, self.output)['reason'], 'record_hash_mismatch')

    def test_external_trusted_digest_detects_rewritten_sidecar(self):
        old = build_conversion_record(**self.kw)
        changed = dict(self.kw, profile_id='f'*32)
        new = build_conversion_record(**changed)
        self.assertTrue(verify_record(new, self.output)['ok'])
        result = verify_record(new, self.output, expected_record_sha256=old['record_sha256'])
        self.assertFalse(result['ok']); self.assertEqual(result['reason'], 'trusted_record_hash_mismatch')

    def test_missing_unsupported_and_malformed_records_fail_closed(self):
        for record in [None, {}, [], {'schema':'future'}, {'schema':'zoevoicegen.provenance.v1'}]:
            with self.subTest(record=record): self.assertFalse(verify_record(record, self.output)['ok'])

    def test_nonfinite_or_invalid_hash_inputs_rejected(self):
        for patch_value in [{'source_sha256':'not-a-hash'}, {'audio':{'seconds':float('nan')}},
                            {'artifact_id':'../outside'}, {'backend_config':{'token':'private'}}]:
            with self.subTest(patch_value=patch_value), self.assertRaises(ValueError):
                build_conversion_record(**dict(self.kw, **patch_value))

    def test_unknown_authorisation_not_manufactured(self):
        record = build_conversion_record(**dict(self.kw, authorisation_record_id=None))
        self.assertEqual(record['authorisation']['status'], 'not_recorded')
        self.assertIsNone(record['authorisation']['record_id'])

    def test_missing_output_is_not_success(self):
        record = build_conversion_record(**self.kw); self.output.unlink()
        self.assertFalse(verify_record(record, self.output)['ok'])

    def test_deterministic_digest_and_detached_metadata(self):
        record = build_conversion_record(**self.kw)
        self.assertEqual(record['record_sha256'], build_conversion_record(**self.kw)['record_sha256'])
        self.kw['audio']['seconds'] = 999
        self.assertEqual(record['audio']['seconds'], 1.)
        json.dumps(record, allow_nan=False)


class StudioIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.root = Path(self.temp.name)
        runner = SimpleNamespace(audio_root=self.root/'audio', provenance_root=self.root/'provenance',
                                 _validate_output=lambda path: {'seconds':1.,'sample_rate':44100,'channels':1})
        self.studio = Studio(ROOT/'modules/ZoeVoiceGen', self.root, runner)
        self.profile = self.studio.store.create('Authorised test profile', True)
        self.source = self.root/'source.wav'; self.source.write_bytes(b'source fixture')
        self.checkpoint_id = uuid.uuid4().hex
        work = self.studio.workdir(self.checkpoint_id); work.mkdir(parents=True)
        (work/'checkpoint.pt').write_bytes(b'checkpoint fixture')
        ck = {'id':self.checkpoint_id, 'sha256':digest(work/'checkpoint.pt'),
              'backend_config':{'content_backend':'mfcc','pitch_backend':'pyin','vocoder_backend':'fallback'}}
        self.profile.update(checkpoints=[ck], selected_checkpoint=self.checkpoint_id)
        self.studio.store.save(self.profile)

    def tearDown(self): self.studio.close(); self.temp.cleanup()

    def run_conversion(self, *, mutate=False):
        def worker(command, **kwargs):
            work = Path(command[command.index('--work')+1])
            spec = json.loads((work/'spec.json').read_text())
            self.assertNotEqual(spec['source'], str(self.source))
            self.assertEqual(Path(spec['source']).read_bytes(), self.source.read_bytes())
            self.assertEqual(Path(spec['source']).parent, work)
            (work/'converted.wav').write_bytes(b'converted fixture')
            if mutate: self.source.write_bytes(b'changed during conversion')
            return SimpleNamespace(returncode=0)
        with patch('modules.ZoeVoiceGen.studio.service.resolve_engine', return_value=self.root), \
             patch('modules.ZoeVoiceGen.studio.service.subprocess.run', side_effect=worker):
            return self.studio.convert(self.profile['id'], self.source)

    def test_studio_uses_versioned_builder(self):
        result = self.run_conversion()
        record = json.loads((self.root/'provenance'/(result['artifact_id']+'.provenance.json')).read_text())
        self.assertEqual(record.get('schema'), 'zoevoicegen.provenance.v1')
        self.assertEqual(record['source_sha256'], digest(self.source))
        self.assertEqual(record['authorisation']['record_id'], self.profile['authorisation']['record_id'])
        self.assertEqual(record['backend']['family'], 'engineering_mel_vc')
        self.assertEqual(record['quality_tier'], 'engineering')

    def test_opt_in_speech_dynamics_is_in_hashed_final_provenance(self):
        def wav(path, amplitudes):
            with wave.open(str(path), 'wb') as out:
                out.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
                for amplitude in amplitudes:
                    samples = [int(32767 * amplitude * math.sin(2 * math.pi * 200 * i / 16000))
                               for i in range(320)]
                    out.writeframes(b''.join(struct.pack('<h', value) for value in samples))
        wav(self.source, [0]*20 + [.35]*60 + [0]*20)
        def worker(command, **kwargs):
            work = Path(command[command.index('--work')+1])
            wav(work/'converted.wav', [.25]*100)
            return SimpleNamespace(returncode=0)
        with patch('modules.ZoeVoiceGen.studio.service.resolve_engine', return_value=self.root), \\
             patch('modules.ZoeVoiceGen.studio.service.subprocess.run', side_effect=worker):
            result = self.studio.convert(self.profile['id'], self.source, preserve_source_dynamics=True)
        self.assertEqual(result['dynamics']['status'], 'applied')
        audio_path = self.root/'audio'/(result['artifact_id']+'.wav')
        record = json.loads((self.root/'provenance'/(result['artifact_id']+'.provenance.json')).read_text())
        self.assertEqual(record['postprocessing']['method'], 'source_envelope_attenuation_v1')
        self.assertEqual(record['output_sha256'], digest(audio_path))
        self.assertTrue(verify_record(record, audio_path)['ok'])

    def test_changed_source_is_not_misbound_to_output(self):
        with self.assertRaisesRegex(ValueError, 'source_changed_during_conversion'):
            self.run_conversion(mutate=True)
        self.assertFalse(list((self.root/'audio').glob('*.wav')))
        self.assertFalse(list((self.root/'provenance').glob('*.json')))

    @unittest.skipUnless(AVAILABLE, 'Provenance implementation missing')
    def test_failed_provenance_leaves_no_exported_audio(self):
        with patch('modules.ZoeVoiceGen.studio.service.build_conversion_record', side_effect=ValueError('record_failed')):
            with self.assertRaisesRegex(ValueError, 'record_failed'): self.run_conversion()
        self.assertFalse(list((self.root/'audio').glob('*.wav')))


if __name__ == '__main__': unittest.main()
