import contextlib
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import wave
import numpy as np
from modules.ZoeVoiceGen import voxlock_whisper_worker as w
from modules.ZoeVoiceGen.voxlock_asr_benchmark import ID


class WhisperWorkerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root/'model.pt'; self.path.write_bytes(b'placeholder')
        self.digest = hashlib.sha256(b'placeholder').hexdigest(); self.version = '20250625'
        self.audio = self.root/'input.wav'; self.wav(1000)
        self.engine = Mock(); self.engine.transcribe.return_value = {'text':' hello '}
        self.load = Mock(return_value=self.engine)
        self.fake = SimpleNamespace(__version__=self.version, load_model=self.load)
        self.addCleanup(patch.stopall); patch.dict(sys.modules, {'whisper':self.fake}).start()

    def wav(self, value, rate=16000):
        with wave.open(str(self.audio),'wb') as f:
            f.setnchannels(1); f.setsampwidth(2); f.setframerate(rate)
            f.writeframes(np.full(rate,value,dtype='<i2').tobytes())

    def run_worker(self): return w.transcribe(self.path,self.digest,self.version,self.audio)

    def test_exact_checkpoint_cpu_and_fixed_options(self):
        result = self.run_worker()
        self.assertEqual(result['text'],'hello'); self.assertTrue(ID.fullmatch(result['model']))
        self.load.assert_called_once_with(str(self.path),device='cpu')
        args,kwargs=self.engine.transcribe.call_args
        np.testing.assert_array_equal(args[0],np.full(16000,1000/32768,dtype=np.float32))
        self.assertEqual(kwargs,{'language':'en','task':'transcribe','fp16':False,'condition_on_previous_text':False,'temperature':0.0,'verbose':None})

    def test_silence_is_not_short_circuited(self):
        self.wav(0); self.run_worker()
        self.assertFalse(np.any(self.engine.transcribe.call_args.args[0]))

    def test_checkpoint_digest_mismatch(self):
        self.path.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'digest'):self.run_worker()
        self.load.assert_not_called()

    def test_missing_or_symlink_checkpoint(self):
        alias=self.root/'alias.pt';alias.symlink_to(self.path);self.path=alias
        with self.assertRaises(ValueError):self.run_worker()
        self.path=self.root/'missing.pt'
        with self.assertRaises(ValueError):self.run_worker()
        self.load.assert_not_called()

    def test_version_mismatch(self):
        self.fake.__version__='different'
        with self.assertRaisesRegex(ValueError,'version'):self.run_worker()
        self.load.assert_not_called()

    def test_wrong_sample_rate(self):
        self.wav(1000,8000)
        with self.assertRaises(ValueError):self.run_worker()
        self.load.assert_not_called()

    def test_output_contract(self):
        for value in (None,{'text':None},{'text':'x'*16001}):
            self.engine.transcribe.return_value=value
            with self.assertRaises(ValueError):self.run_worker()

    def test_cli_json_only(self):
        def infer(*a,**k): print('decoder diagnostic');return {'text':'hello'}
        self.engine.transcribe.side_effect=infer
        out,err=io.StringIO(),io.StringIO()
        args=['--checkpoint',str(self.path),'--checkpoint-sha256',self.digest,'--whisper-version',self.version,str(self.audio)]
        with contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):
            self.assertEqual(w.main(args),0)
        self.assertEqual(json.loads(out.getvalue())['model'],w.model_id(self.digest,self.version));self.assertIn('decoder diagnostic',err.getvalue())

    def test_bad_identifier(self):
        for digest,version in [('wrong',self.version),(self.digest,'bad version'),(self.digest,'x'*17)]:
            with self.assertRaises(ValueError):w.model_id(digest,version)

if __name__=='__main__':unittest.main()
