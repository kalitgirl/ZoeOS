"""Offline regression tests for research measurements, not model quality claims."""
from __future__ import annotations

import copy
import importlib.util
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import struct
import wave
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
NAME = 'modules.ZoeVoiceGen.research_eval'
AVAILABLE = importlib.util.find_spec(NAME) is not None
if AVAILABLE:
    from modules.ZoeVoiceGen import research_eval as ev


class ImplementationTests(unittest.TestCase):
    def test_evaluator_exists(self):
        self.assertTrue(AVAILABLE, 'Executable research evaluator must replace prose-only tests')


@unittest.skipUnless(AVAILABLE, 'Evaluator has not been implemented')
class MetricsTests(unittest.TestCase):
    def test_si_sdr_known_orthogonal_noise(self):
        ref = [1., -1., 1., -1.]
        noise = [1., 1., -1., -1.]
        estimate = [a + .1*b for a, b in zip(ref, noise)]
        self.assertAlmostEqual(ev.si_sdr(ref, estimate), 20., places=8)

    def test_si_sdr_scale_and_dc_invariant(self):
        ref = [1., -1., 1., -1.]
        out = [1.1, -.9, .9, -1.1]
        self.assertAlmostEqual(ev.si_sdr(ref, out), ev.si_sdr(ref, [x*4+7 for x in out]))

    def test_degenerate_metrics_rejected(self):
        for ref, out in [([], []), ([0, 0], [1, -1]), ([1, -1], [0, 0]),
                         ([1, -1], [1]), ([1, math.nan], [1, 2]), ([True, 2], [1, 2])]:
            with self.subTest(ref=ref, out=out), self.assertRaises(ValueError):
                ev.si_sdr(ref, out)

    def test_scale_floor_does_not_destroy_quiet_audio(self):
        ref = [1e-16, -1e-16, 1e-16, -1e-16]
        out = [1.1e-16, -.9e-16, .9e-16, -1.1e-16]
        self.assertAlmostEqual(ev.si_sdr(ref, out), 20.)

    def test_perfect_and_orthogonal_are_finite(self):
        ref = [1, -1, 1, -1]
        self.assertEqual(ev.si_sdr(ref, ref), 120.)
        self.assertEqual(ev.si_sdr(ref, [1, 1, -1, -1]), -120.)

    def test_isolation_improvement_measured(self):
        ref = [1, -1, 1, -1]
        result = ev.isolation_metrics(ref, [2, 0, 0, -2], [1.1, -.9, .9, -1.1])
        self.assertAlmostEqual(result['si_sdri_db'], 20.)
        self.assertFalse(result['production_ready'])

    def test_absent_target_uses_attenuation_not_si_sdr(self):
        result = ev.isolation_metrics([0]*4, [1, -1, 1, -1], [.1, -.1, .1, -.1])
        self.assertEqual(result['target_state'], 'absent')
        self.assertIsNone(result['si_sdri_db'])
        self.assertAlmostEqual(result['attenuation_db'], 20.)

    def test_wrong_speaker_still_returns_negative_margin(self):
        result = ev.identity_metrics([1, 0], [0, 1], [1, 0])
        self.assertEqual(result['target_minus_source_cosine'], -1.)
        self.assertFalse(result['anonymity_verified'])

    def test_embeddings_reject_silent_nonfinite_mismatched(self):
        for values in [[0, 0], [1], [math.inf, 0]]:
            with self.subTest(values=values), self.assertRaises(ValueError):
                ev.identity_metrics([1, 0], [0, 1], values)

    def test_pcm_wavs_are_measured_without_model_downloads(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = [Path(tmp)/f'{name}.wav' for name in ('target','mixture','estimate')]
            signals = [[1000,-1000,1000,-1000], [2000,0,0,-2000], [1100,-900,900,-1100]]
            for path, signal in zip(paths, signals):
                with wave.open(str(path),'wb') as out:
                    out.setparams((1,2,16000,len(signal),'NONE','not compressed'))
                    out.writeframes(struct.pack('<4h', *signal))
            self.assertAlmostEqual(ev.isolation_from_wavs(*paths)['si_sdri_db'], 20.)
            with wave.open(str(paths[-1]),'wb') as out:
                out.setparams((1,2,8000,4,'NONE','not compressed'))
                out.writeframes(struct.pack('<4h', *signals[-1]))
            with self.assertRaisesRegex(ValueError, 'sample_rate'):
                ev.isolation_from_wavs(*paths)

    def test_word_error_rate_counts_insertions(self):
        self.assertEqual(ev.word_error_rate('one', 'one two three'), 2.)
        self.assertEqual(ev.word_error_rate('one two', 'one three'), .5)
        with self.assertRaises(ValueError):
            ev.word_error_rate('', 'one')


@unittest.skipUnless(AVAILABLE, 'Evaluator has not been implemented')
class EvidenceTests(unittest.TestCase):
    def pairs(self, shortcut=False):
        return [{'pair_id': origin, 'origin': origin, 'marked': marked,
                 'synthetic_score': float(marked if shortcut else origin == 'synthetic')}
                for origin in ('authentic', 'synthetic') for marked in (False, True)]

    def observations(self):
        return [{'case_id': 'case1', 'transform': name, 'detected': True,
                 'expected_bits': '0101', 'recovered_bits': '0101'} for name in ev.TRANSFORMS]

    def test_marking_is_not_used_as_ground_truth(self):
        result = ev.watermark_independence(self.pairs())
        self.assertEqual(result['shortcut_check'], 'pass')
        self.assertEqual(result['paired_flip_rate'], 0.)
        self.assertEqual(result['cells']['authentic/marked']['error_rate'], 0.)

    def test_shortcut_detector_is_caught(self):
        result = ev.watermark_independence(self.pairs(True))
        self.assertEqual(result['shortcut_check'], 'fail')
        self.assertEqual(result['paired_flip_rate'], 1.)
        self.assertEqual(result['cells']['authentic/marked']['error_rate'], 1.)

    def test_constant_detector_not_claimed_good_quality(self):
        rows = self.pairs()
        for row in rows: row['synthetic_score'] = 0.
        result = ev.watermark_independence(rows)
        self.assertEqual(result['shortcut_check'], 'pass')
        self.assertEqual(result['cells']['synthetic/marked']['error_rate'], 1.)
        self.assertFalse(result['production_ready'])

    def test_missing_cell_and_unpaired_examples_incomplete(self):
        self.assertEqual(ev.watermark_independence(self.pairs()[:-1])['status'], 'incomplete')
        rows = self.pairs(); rows[0]['pair_id'] = 'different'
        self.assertEqual(ev.watermark_independence(rows)['status'], 'incomplete')

    def test_duplicate_and_invalid_scores_rejected(self):
        rows = self.pairs()
        with self.assertRaises(ValueError): ev.watermark_independence(rows + [rows[0]])
        for value in (True, math.nan, -0.1, 1.1):
            changed = copy.deepcopy(rows); changed[0]['synthetic_score'] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                ev.watermark_independence(changed)

    def test_robustness_reports_each_transform(self):
        result = ev.watermark_robustness(self.observations())
        self.assertEqual(result['robustness_check'], 'pass')
        self.assertEqual(set(result['transforms']), set(ev.TRANSFORMS))

    def test_missing_self_vc_not_passed(self):
        rows = [r for r in self.observations() if r['transform'] != 'self_vc']
        result = ev.watermark_robustness(rows)
        self.assertEqual(result['status'], 'incomplete')
        self.assertEqual(result['robustness_check'], 'not_run')

    def test_bit_errors_and_failed_detection_both_fail(self):
        for key, value in [('recovered_bits', '1010'), ('detected', False)]:
            rows = self.observations(); rows[1][key] = value
            self.assertEqual(ev.watermark_robustness(rows)['robustness_check'], 'fail')

    def test_failed_baseline_not_robustness_success(self):
        rows = self.observations(); rows[0]['detected'] = False
        self.assertEqual(ev.watermark_robustness(rows)['robustness_check'], 'fail')

    def test_mismatched_payload_or_case_rejected_or_incomplete(self):
        rows = self.observations(); rows[1]['expected_bits'] = '1111'
        with self.assertRaises(ValueError): ev.watermark_robustness(rows)
        rows = self.observations(); rows[1]['case_id'] = 'different'
        self.assertEqual(ev.watermark_robustness(rows)['status'], 'incomplete')

    def test_empty_bitstrings_not_treated_as_success(self):
        rows = self.observations(); rows[1]['expected_bits'] = rows[1]['recovered_bits'] = ''
        with self.assertRaises(ValueError): ev.watermark_robustness(rows)

    def test_manipulation_missing_operation_incomplete(self):
        result = ev.manipulation_coverage([{'case_id':'one', 'operation':'voice_conversion',
                                           'status':'measured', 'provenance':'match'}])
        self.assertEqual(result['status'], 'incomplete')
        self.assertIn('native_tts', result['missing'])

    def test_failed_or_unverified_manipulation_not_passed(self):
        rows = [{'case_id': op, 'operation': op, 'status':'measured', 'provenance':'match'}
                for op in ev.OPERATIONS]
        self.assertEqual(ev.manipulation_coverage(rows)['status'], 'measured')
        rows[0]['provenance'] = 'mismatch'
        self.assertEqual(ev.manipulation_coverage(rows)['status'], 'failed')
        rows[0]['provenance'] = 'not_run'
        self.assertEqual(ev.manipulation_coverage(rows)['status'], 'incomplete')

    def test_empty_manifest_is_not_run_and_never_quality_evidence(self):
        result = ev.evaluate({'schema': ev.INPUT_SCHEMA})
        self.assertTrue(all(e['status'] == 'not_run' for e in result['experiments'].values()))
        self.assertFalse(result['production_ready'])
        self.assertFalse(result['runtime_readiness_changed'])
        json.dumps(result, allow_nan=False)

    def test_measurement_requires_pinned_backend_identity(self):
        with self.assertRaises(ValueError):
            ev.evaluate({'schema':ev.INPUT_SCHEMA, 'watermark_independence':{'cases': self.pairs()}})

    def test_cli_rejects_duplicate_keys_and_nonfinite_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'input.json'
            for raw in ['{"schema":"x","schema":"y"}', '{"schema":NaN}']:
                path.write_text(raw)
                proc = subprocess.run([sys.executable, '-m', NAME, str(path)], cwd=ROOT,
                                      capture_output=True, text=True)
                self.assertEqual(proc.returncode, 2, proc.stderr)

    def test_unrelated_context_cannot_stand_in_for_detector(self):
        with self.assertRaises(ValueError):
            ev.evaluate({'schema':ev.INPUT_SCHEMA, 'watermark_independence':{
                'cases':self.pairs(), 'context':{'unrelated':{'name':'demo','revision':'v1'}}}})

    def test_empty_section_without_context_is_not_run(self):
        result = ev.evaluate({'schema':ev.INPUT_SCHEMA, 'watermark_independence':{'context':{}, 'cases':[]}})
        self.assertEqual(result['experiments']['watermark_independence']['status'], 'not_run')

    def test_complete_evidence_report_retains_context_not_embeddings(self):
        backend = {'name':'test-fixture-only', 'revision':'fixture-v1'}
        evidence = {'schema':ev.INPUT_SCHEMA,
            'watermark_independence':{'context':{'detector':backend,'watermark':backend},'cases':self.pairs()},
            'watermark_robustness':{'context':{'watermark':backend,'converter':backend,'transforms':backend},'cases':self.observations()},
            'identity_leakage':{'context':{'converter':backend,'embedding_model':backend},
                'cases':[{'case_id':'identity', 'source':[1,0], 'target':[0,1], 'converted':[0,1]}]},
            'isolation':{'context':{'separator':backend},'cases':[{'case_id':'isolation',
                'operation':'target_speaker_extraction','sample_rate':16000,
                'reference':[1,-1,1,-1], 'mixture':[2,0,0,-2], 'estimate':[1.1,-.9,.9,-1.1]}]},
            'manipulation_coverage':{'context':{'generator':backend,'provenance_verifier':backend},
                'cases':[{'case_id':op,'operation':op,'status':'measured','provenance':'match'} for op in ev.OPERATIONS]}}
        result = ev.evaluate(evidence)
        self.assertTrue(all(e['status']=='measured' for e in result['experiments'].values()))
        self.assertEqual(result['experiments']['identity_leakage']['context']['embedding_model'], backend)
        self.assertNotIn('converted', result['experiments']['identity_leakage']['cases'][0])
        self.assertFalse(result['production_ready'])

    def test_cli_missing_evidence_nonzero_and_json_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'input.json'; path.write_text(json.dumps({'schema':ev.INPUT_SCHEMA}))
            proc = subprocess.run([sys.executable, '-m', NAME, str(path)], cwd=ROOT,
                                  capture_output=True, text=True)
            self.assertEqual(proc.returncode, 3, proc.stderr)
            self.assertEqual(json.loads(proc.stdout)['evidence_basis'], 'caller_supplied_measurements')


if __name__ == '__main__': unittest.main()
