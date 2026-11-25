import hashlib
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
from zoeos_integration import isolation_benchmark as bench
from zoeos_integration import zoespeech_isolation as iso
import test_target_isolation as transport


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.rows=[]; self.outputs={}
        self.env=patch.dict(os.environ,{'ZOEOS_SPEECH_ISOLATION_MODEL':'test-model'},clear=True)
        self.env.start(); self.addCleanup(self.env.stop)
        self.config=patch.object(iso,'configuration',return_value={'enabled':True,'configured':True})
        self.config.start(); self.addCleanup(self.config.stop)

    def add(self, category='competing_speaker', group=None):
        i=len(self.rows); n=16000
        target=[0]*n if category=='target_absent' else [1000*(-1)**j for j in range(n)]
        noise=[(500+i*20)*(-1)**(j//2) for j in range(n)]
        mixture=[x+y for x,y in zip(target,noise)] if category!='clean' else [x+i*(-1)**(j//2) for j,x in enumerate(target)]
        ref=struct.pack(f'<{n}h',*target); mix=struct.pack(f'<{n}h',*mixture)
        estimate=ref if category!='target_absent' else struct.pack(f'<{n}h',*[(-1)**j for j in range(n)])
        self.outputs[mix]=estimate
        a,b=self.root/f'ref{i}.wav',self.root/f'mix{i}.wav'
        iso._write_wav(a,ref); iso._write_wav(b,mix)
        self.rows.append(dict(id=f'case{i}',group=group or f'group{i}',category=category,reference=a.name,mixture=b.name,
                             reference_sha256=hashlib.sha256(a.read_bytes()).hexdigest(),mixture_sha256=hashlib.sha256(b.read_bytes()).hexdigest()))
        return mix

    def raw(self):
        return json.dumps(dict(schema_version=1,fixture_kind='synthetic',model='test-model',cases=self.rows)).encode()

    def evaluate(self, fn=None):
        with patch.object(iso,'isolate',side_effect=fn or self.outputs.__getitem__):
            return bench.evaluate(self.raw(),self.root)

    def test_pass_through_is_not_separation(self):
        self.add(); r=self.evaluate(lambda pcm:pcm)
        self.assertEqual(r['state'],'criteria_not_met'); self.assertAlmostEqual(r['cases'][0]['metrics']['si_sdri_db'],0)

    def test_good_synthetic_output_not_production_ready(self):
        for c in bench.CATEGORIES:
            self.add(c); self.add(c)
        r=self.evaluate()
        self.assertEqual(r['state'],'criteria_met_for_review'); self.assertFalse(r['production_ready'])
        self.assertFalse(r['speaker_accuracy_verified']); self.assertFalse(r['cpu_only_verified'])
        self.assertGreater(r['cases'][-1]['metrics']['attenuation_db'],20)

    def test_one_case_insufficient_coverage(self):
        self.add(); self.assertEqual(self.evaluate()['state'],'insufficient_coverage')

    def test_duplicate_groups_do_not_establish_coverage(self):
        for c in bench.CATEGORIES:
            self.add(c,'same'); self.add(c,'same')
        self.assertEqual(self.evaluate()['state'],'insufficient_coverage')

    def test_disabled_no_execution(self):
        self.add()
        with patch.object(iso,'configuration',return_value={'enabled':False,'configured':False}), patch.object(iso,'isolate') as run:
            self.assertEqual(bench.evaluate(self.raw(),self.root)['state'],'not_run'); run.assert_not_called()

    def test_failed_case_not_dropped(self):
        self.add(); self.add()
        def fail(pcm): raise RuntimeError('target_isolation_failed')
        r=self.evaluate(fail); self.assertEqual(r['state'],'failed_or_incomplete'); self.assertEqual([x['status'] for x in r['cases']],['failed','failed'])

    def test_model_mismatch_no_execution(self):
        self.add()
        with patch.dict(os.environ,{'ZOEOS_SPEECH_ISOLATION_MODEL':'other'}), patch.object(iso,'isolate') as run:
            with self.assertRaisesRegex(ValueError,'configured_model_mismatch'): bench.evaluate(self.raw(),self.root)
            run.assert_not_called()

    def test_manifest_validated_before_backend(self):
        self.add(); self.add(); self.rows[-1]['mixture_sha256']='0'*64
        with patch.object(iso,'isolate') as run:
            with self.assertRaises(ValueError): bench.evaluate(self.raw(),self.root)
            run.assert_not_called()

    def test_duplicate_mixture_and_path_escape(self):
        self.add(); self.add(); self.rows[-1]['mixture']=self.rows[0]['mixture']; self.rows[-1]['mixture_sha256']=self.rows[0]['mixture_sha256']
        with self.assertRaises(ValueError): self.evaluate()
        self.rows.pop(); self.rows[0]['reference']='../outside.wav'
        with self.assertRaises(ValueError): self.evaluate()

    def test_silent_output_failure_retained(self):
        self.add('target_absent'); self.assertEqual(self.evaluate(lambda pcm:bytes(len(pcm)))['state'],'failed_or_incomplete')


class ActualBridgeBenchmarkTests(unittest.TestCase):
    def test_real_subprocess_passthrough_rejected(self):
        f=transport.IsolationTests(); f.setUp(); self.addCleanup(f.doCleanups)
        b=BenchmarkTests(); b.setUp(); self.addCleanup(b.doCleanups)
        # Restore the real bridge configuration while retaining the worker fixture.
        b.config.stop()
        os.environ.update(f.env)
        b.add()
        # The already-provisioned fake worker implements the exact RC44 CLI.
        worker=f.root/'worker.py'
        worker.write_text(transport.WORKER.replace("out.writeframes((b'\\x00\\x00' if mode=='silent' else b'\\x02\\x00')*(frames-1 if mode=='short' else frames))", "out.writeframes(wave.open(p['source_audio'],'rb').readframes(frames))"))
        raw=json.dumps(dict(schema_version=1,fixture_kind='synthetic',model='approved-local',cases=b.rows)).encode()
        report=bench.evaluate(raw,b.root)
        self.assertEqual(report['state'],'criteria_not_met')
        self.assertAlmostEqual(report['cases'][0]['metrics']['si_sdri_db'],0)
        self.assertFalse(Path(f.trace.read_text()).exists())


if __name__=='__main__': unittest.main()
