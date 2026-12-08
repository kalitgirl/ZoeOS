import json
import sys
import unittest
from unittest.mock import patch
import test_voxlock_asr_benchmark as fixtures
from modules.ZoeVoiceGen import voxlock_asr_benchmark as b
from modules.ZoeVoiceGen import voxlock_asr_metrics as metrics

WORKER = '''import sys, wave, struct, json
from pathlib import Path
model=sys.argv[1]; p=Path(sys.argv[2]); assert p.name=='input.wav'
with wave.open(str(p),'rb') as w: v=struct.unpack('<h',w.readframes(1))[0]
text=('hello world' if v==1000 else ('noise' if v else '')) if model=='native' else ('hello' if v==1000 else ('noise' if v else ''))
perf={'model_load_seconds':0.,'decode_seconds':0.,'peak_rss_bytes':4096}
if model=='invalid': perf['decode_seconds']=-1
print(json.dumps(dict(ok=True,model=model,text=text,performance=perf)))
'''

class ComparisonTests(unittest.TestCase):
    def setUp(self):
        self.fixture=fixtures.ASRBenchmarkTests('test_actual_cli_paired_controls')
        self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        self.fixture.worker.write_text(WORKER)
    def compare(self,other='onnx'):
        f=self.fixture
        return b.evaluate(f.manifest,f.transcripts,f.root,f.hashes,[sys.executable,str(f.worker),'native'],'native',comparison=([sys.executable,str(f.worker),other],other))
    def fake_asr(self, command, model, path, *, measured=False):
        import wave,struct
        with wave.open(str(path),'rb') as w: v=struct.unpack('<h',w.readframes(1))[0]
        if model=='invalid': raise ValueError('invalid_performance_metadata')
        words=(['hello','world'] if model=='native' else ['hello']) if v==1000 else (['noise'] if v else [])
        return words,{'model_load_seconds':0.,'decode_seconds':0.,'peak_rss_bytes':4096,'wall_seconds':.01}
    def test_shared_isolation_and_paired_metrics(self):
        with patch.object(b,'_asr',side_effect=self.fake_asr): r=self.compare()
        self.assertEqual(r['state'],'measured_for_review');self.assertEqual(self.fixture.engine.isolate.call_count,8)
        self.assertTrue(r['shared_isolation_per_case']);self.assertEqual(r['summaries']['native']['isolated_wer'],0)
        self.assertEqual(r['summaries']['onnx']['isolated_wer'],.5);self.assertEqual(r['summaries']['native']['mixture_wer'],1)
        self.assertEqual(r['summaries']['onnx']['isolated_absent_words'],0)
        self.assertFalse(r['production_ready']);self.assertEqual(r['summaries']['native']['isolated_performance']['max_peak_rss_bytes'],4096)
        self.assertTrue(all('isolated_sha256' in row and len(row['backends'])==2 for row in r['cases']))
    def test_invalid_metrics_fail_without_summary(self):
        f=self.fixture;f.data['cases']=f.data['cases'][:1];f.texts={f.data['cases'][0]['id']:'hello world'};f.save()
        with patch.object(b,'_asr',side_effect=self.fake_asr): r=self.compare('invalid')
        self.assertEqual(r['state'],'incomplete_or_failed');self.assertIsNone(r['summaries'])
        self.assertEqual(r['cases'][0]['backends']['native']['status'],'measured');self.assertEqual(r['cases'][0]['backends']['invalid']['status'],'failed')
    def test_duplicate_identity_rejected_before_inference(self):
        with self.assertRaises(ValueError):self.compare('native')
        self.fixture.engine.isolate.assert_not_called()
    def test_performance_metadata_transport(self):
        f=self.fixture
        words,perf=b._asr([sys.executable,str(f.worker),'native'],'native',f.root/'enroll.wav',measured=True)
        self.assertEqual(words,['noise']);self.assertEqual(perf['peak_rss_bytes'],4096)
        with self.assertRaises(ValueError): b._asr([sys.executable,str(f.worker),'invalid'],'invalid',f.root/'enroll.wav',measured=True)
    def test_rss_unit_conversion(self):
        from types import SimpleNamespace
        with patch('resource.getrusage',return_value=SimpleNamespace(ru_maxrss=10)):
            with patch.object(metrics.sys,'platform','linux'):self.assertEqual(metrics.peak_rss_bytes(),10240)
            with patch.object(metrics.sys,'platform','darwin'):self.assertEqual(metrics.peak_rss_bytes(),10)
            with patch.object(metrics.sys,'platform','win32'):self.assertIsNone(metrics.peak_rss_bytes())

# Import the fixture module, not its TestCase into discovery namespace.
