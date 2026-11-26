import hashlib
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch
import wave
import numpy as np
from modules.ZoeVoiceGen import voxlock_asr_benchmark as b

# Deliberate deterministic control, NOT speech recognition.
ASR = '''import sys, wave, struct, json
from pathlib import Path
p=Path(sys.argv[1]); assert p.name=='input.wav'; assert len(list(p.parent.iterdir()))==1
with wave.open(str(p),'rb') as w: v=struct.unpack('<h',w.readframes(1))[0]
print(json.dumps({'ok':True,'model':'control','text':'hello world' if v==1000 else ('noise' if v else '')}))
'''

class ASRBenchmarkTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
        self.hashes=[]
        for name in b.candidate.FILES:
            raw=name.encode();(self.root/name).write_bytes(raw);self.hashes.append(hashlib.sha256(raw).hexdigest())
        self.manifest=self.root/'manifest.json';self.transcripts=self.root/'transcripts.json'
        self.worker=self.root/'asr.py';self.worker.write_text(ASR)
        self.data=dict(schema_version=1,enrollment='enroll.wav',cases=[]);self.texts={}
        self.wav('enroll.wav',2000,5)
        for i,c in enumerate(b.CATEGORIES):
            for j in range(2):
                k=f'{c}-{j}'; self.wav(k+'-ref.wav',0 if c=='target_absent' else 1000)
                self.wav(k+'-mix.wav',3000+i*2+j)
                self.data['cases'].append(dict(id=k,category=c,reference=k+'-ref.wav',mixture=k+'-mix.wav'))
                self.texts[k]='' if c=='target_absent' else 'Hello, WORLD!'
        self.save()
        self.engine=Mock();self.engine.enroll.get_providers.return_value=['CPUExecutionProvider'];self.engine.chunk.get_providers.return_value=['CPUExecutionProvider']
        self.engine.isolate.side_effect=lambda audio,sample: np.full_like(audio,1000/32768) if audio[0]*32768<3006 else np.zeros_like(audio)
        self.fake=types.SimpleNamespace(__version__=b.candidate.VERSION,VoxLock=Mock(return_value=self.engine))
        self.addCleanup(patch.stopall);patch.dict(sys.modules,{'voxlock':self.fake}).start()
    def wav(self,name,value,sec=1):
        with wave.open(str(self.root/name),'wb') as w:
            w.setnchannels(1);w.setsampwidth(2);w.setframerate(16000);w.writeframes(np.full(16000*sec,value,dtype='<i2').tobytes())
    def save(self):self.manifest.write_text(json.dumps(self.data));self.transcripts.write_text(json.dumps(self.texts))
    def report(self,model='control'):return b.evaluate(self.manifest,self.transcripts,self.root,self.hashes,[sys.executable,str(self.worker)],model)
    def test_actual_cli_paired_controls(self):
        r=self.report();self.assertEqual(r['state'],'measured_for_review');self.assertEqual(r['summary']['mixture_wer'],1);self.assertEqual(r['summary']['isolated_wer'],0)
        self.assertEqual(r['summary']['mixture_absent_words'],2);self.assertEqual(r['summary']['isolated_absent_words'],0)
        self.assertFalse(r['production_ready']);self.assertNotIn('Hello',json.dumps(r));self.assertEqual(len(r['cases']),8)
    def test_normalisation_and_insertions(self):
        self.assertEqual(b._tokens('ＣＡＮ’T,  HELLO!'),["can't",'hello']);self.assertEqual(b._distance(['a'],['a','b','c']),2)
        self.assertEqual(b._distance([],['a','b']),2)
    def test_missing_or_extra_transcripts_preflight(self):
        self.texts['extra']='x';self.save()
        with self.assertRaises(ValueError):self.report()
        self.fake.VoxLock.assert_not_called()
    def test_wrong_model_fails_without_summary(self):
        self.data['cases']=self.data['cases'][:1];self.texts={self.data['cases'][0]['id']:'hello world'};self.save()
        r=self.report('wrong');self.assertEqual(r['cases'][0]['status'],'failed');self.assertIsNone(r['summary'])
    def test_target_absent_text_rejected(self):
        self.texts['target_absent-1']='word';self.save()
        with self.assertRaises(ValueError):self.report()
        self.fake.VoxLock.assert_not_called()
    def test_duplicate_mixture_preflight(self):
        self.data['cases'][1]['mixture']=self.data['cases'][0]['mixture'];self.save()
        with self.assertRaises(ValueError):self.report()
    def test_incomplete_coverage(self):
        self.data['cases']=self.data['cases'][:1];self.texts={self.data['cases'][0]['id']:'hello world'};self.save()
        r=self.report();self.assertEqual(r['state'],'incomplete_or_failed');self.assertEqual(r['cases'][0]['status'],'measured')
    def test_failed_inference_preserved(self):
        self.engine.isolate.side_effect=RuntimeError('failure');r=self.report()
        self.assertTrue(all(x['status']=='failed' for x in r['cases']));self.assertIsNone(r['summary'])

if __name__=='__main__':unittest.main()
