import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave
from modules.ZoeVoiceGen import isolation_validation as v

WORKER = '''import json, pathlib, sys, shutil
r=json.loads(pathlib.Path(sys.argv[sys.argv.index('--request')+1]).read_text())
assert r['mode']=='target' and r['keep_intermediates'] is False
shutil.copyfile(r['source_audio'],sys.argv[sys.argv.index('--output')+1])
print(json.dumps(dict(ok=True,operation='voice_isolation',model='passthrough',target_speaker_extraction=True)))
'''

class ValidationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name); self.path=self.root/'manifest.json'
        self.worker=self.root/'worker.py'; self.worker.write_text(WORKER)
        self.command=[sys.executable,str(self.worker)]
        self.data={'schema_version':1,'enrollment':'enroll.wav','cases':[]}
        self.wav('enroll.wav',[1000,-1000]*40000)
        self.outputs={}
        for c in v.CATEGORIES:
            for i in range(2):
                key=f'{c}-{i}'; k=len(self.outputs)+1
                target=[0,0,0,0]*4000 if c=='target_absent' else [1000,-1000,1000,-1000]*4000
                mix=[a+b for a,b in zip(target,[500*k,500*k,-500*k,-500*k]*4000)]
                self.wav(key+'-ref.wav',target); self.wav(key+'-mix.wav',mix)
                self.outputs[key]=tuple(target)
                self.data['cases'].append(dict(id=key,category=c,reference=key+'-ref.wav',mixture=key+'-mix.wav'))
        self.save()
    def wav(self,name,samples):
        with wave.open(str(self.root/name),'wb') as w:
            w.setnchannels(1);w.setsampwidth(2);w.setframerate(v.RATE);w.writeframes(struct.pack(f'<{len(samples)}h',*samples))
    def save(self): self.path.write_text(json.dumps(self.data))
    def report(self): return v.evaluate(self.path,self.command,'passthrough')
    def oracle(self,*args):
        # Match by actual mixture bytes; not an extraction algorithm.
        source=args[2]
        for row in self.data['cases']:
            if source==(self.root/row['mixture']).read_bytes(): return self.outputs[row['id']], 'a'*64, .25
        raise AssertionError('unknown case')
    def test_passthrough_fails_all_cases(self):
        r=self.report();self.assertEqual(r['state'],'criteria_not_met_or_incomplete')
        self.assertEqual(len(r['cases']),8)
        self.assertTrue(all(c['status']=='measured' and not c['quality_criteria_met'] for c in r['cases']))
        self.assertFalse(r['production_ready'])
    def test_oracle_silence_and_coverage(self):
        with patch.object(v,'_invoke',side_effect=self.oracle): r=self.report()
        self.assertEqual(r['state'],'criteria_met_for_review')
        self.assertEqual(r['cases'][-1]['metrics']['attenuation_db'],120)
        self.assertFalse(r['runtime_readiness_changed']);self.assertFalse(r['asr_intelligibility_measured'])
    def test_insufficient_coverage(self):
        self.data['cases']=self.data['cases'][:1];self.save()
        with patch.object(v,'_invoke',side_effect=self.oracle): r=self.report()
        self.assertEqual(r['state'],'criteria_not_met_or_incomplete')
    def test_duplicate_case_and_mixture_preflight(self):
        self.data['cases'][1]['mixture']=self.data['cases'][0]['mixture'];self.save()
        with patch.object(v,'_invoke') as fn:
            with self.assertRaises(ValueError): self.report()
            fn.assert_not_called()
    def test_wrong_target_condition(self):
        self.data['cases'][0]['category']='target_absent';self.save()
        with self.assertRaises(ValueError): self.report()
    def test_bad_path(self):
        self.data['cases'][0]['reference']='../outside.wav';self.save()
        with self.assertRaises(ValueError): self.report()
    def test_silent_present_rejected(self):
        with patch.object(v,'_invoke',return_value=((0,)*16000,'a'*64,.25)): r=self.report()
        self.assertFalse(r['cases'][0]['quality_criteria_met'])
        self.assertTrue(r['cases'][-1]['quality_criteria_met'])
    def test_backend_failure_does_not_disappear(self):
        with patch.object(v,'_invoke',side_effect=OSError): r=self.report()
        self.assertEqual(len(r['cases']),8);self.assertTrue(all(c['status']=='failed' for c in r['cases']))
    def test_wrong_model_claim(self):
        self.data['cases']=self.data['cases'][:1];self.save()
        r=v.evaluate(self.path,self.command,'different');self.assertEqual(r['cases'][0]['status'],'failed')
    def test_enrollment_reuse_rejected(self):
        self.data['cases'][0]['reference']='enroll.wav';self.save()
        with self.assertRaises(ValueError): self.report()

if __name__=='__main__': unittest.main()
