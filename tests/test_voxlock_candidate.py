import contextlib
import hashlib
import io
import json
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import Mock,patch
import wave
import numpy as np
from modules.ZoeVoiceGen import voxlock_candidate as v

class CandidateTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.hashes=[]
        for name in v.FILES:
            raw=name.encode();(self.root/name).write_bytes(raw);self.hashes.append(hashlib.sha256(raw).hexdigest())
        self.wav('mix.wav',1,1000);self.wav('ref.wav',5,2000)
        self.request=self.root/'request.json';self.output=self.root/'out.wav'
        self.data=dict(schema_version=1,operation='voice_isolation',mode='target',source_audio=str(self.root/'mix.wav'),target_reference=str(self.root/'ref.wav'),sample_rate=16000,cleanup=False,keep_intermediates=False)
        self.save()
        self.engine=Mock();self.engine.enroll.get_providers.return_value=['CPUExecutionProvider'];self.engine.chunk.get_providers.return_value=['CPUExecutionProvider']
        self.engine.isolate.return_value=np.zeros(16000,dtype=np.float32)
        self.factory=Mock(return_value=self.engine)
        self.fake=types.SimpleNamespace(__version__=v.VERSION,VoxLock=self.factory)
        self.addCleanup(patch.stopall);patch.dict('sys.modules',{'voxlock':self.fake}).start()
    def wav(self,name,seconds,value):
        with wave.open(str(self.root/name),'wb') as w:
            w.setnchannels(1);w.setsampwidth(2);w.setframerate(16000);w.writeframes(np.full(16000*seconds,value,dtype='<i2').tobytes())
    def save(self): self.request.write_text(json.dumps(self.data))
    def run_candidate(self): return v.run(self.request,self.output,self.root,self.hashes)
    def test_explicit_reference_and_local_cpu(self):
        r=self.run_candidate();self.assertTrue(r['research_only']);self.assertFalse(r['production_ready'])
        self.factory.assert_called_once_with(model_dir=str(self.root),precision='int8',threads=1)
        self.assertEqual(self.engine.isolate.call_args.kwargs['sample'].shape,(80000,))
        with wave.open(str(self.output),'rb') as w:self.assertEqual(w.readframes(16000),bytes(32000))
    def test_hash_mismatch(self):
        (self.root/v.FILES[0]).write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'digest_mismatch'):self.run_candidate()
        self.factory.assert_not_called()
    def test_missing_chunk_no_fallback(self):
        (self.root/v.FILES[1]).unlink()
        with self.assertRaises(ValueError):self.run_candidate()
        self.factory.assert_not_called()
    def test_missing_reference(self):
        self.data.pop('target_reference');self.save()
        with self.assertRaises(ValueError):self.run_candidate()
        self.factory.assert_not_called()
    def test_silent_reference(self):
        self.wav('ref.wav',5,0)
        with self.assertRaisesRegex(ValueError,'silent'):self.run_candidate()
    def test_provider_rejected(self):
        self.engine.chunk.get_providers.return_value=['CUDAExecutionProvider','CPUExecutionProvider']
        with self.assertRaisesRegex(ValueError,'cpu_only'):self.run_candidate()
        self.engine.isolate.assert_not_called()
    def test_invalid_output(self):
        for arr in (np.zeros(1),np.full(16000,np.nan),np.full(16000,2.),np.zeros(16000,dtype=np.int16)):
            self.engine.isolate.return_value=arr
            with self.assertRaises(ValueError):self.run_candidate()
            self.assertFalse(self.output.exists())
    def test_wrong_version(self):
        self.fake.__version__='1.4.0'
        with self.assertRaisesRegex(ValueError,'unsupported'):self.run_candidate()
    def test_health_never_enables_live(self):
        s=io.StringIO()
        with contextlib.redirect_stdout(s):rc=v.main(['--model-dir',str(self.root),'--enroll-sha256',self.hashes[0],'--chunk-sha256',self.hashes[1],'--health'])
        self.assertEqual(rc,0);self.assertFalse(json.loads(s.getvalue())['operations']['voice_isolation']['target_speaker_extraction_ready']);self.factory.assert_not_called()
    def test_no_overwrite(self):
        self.output.write_bytes(b'keep')
        with self.assertRaises(FileExistsError):self.run_candidate()
        self.assertEqual(self.output.read_bytes(),b'keep')

if __name__=='__main__':unittest.main()
