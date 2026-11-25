import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock,patch
from types import SimpleNamespace
import wave
import numpy as np
from modules.ZoeVoiceGen import voxlock_onnx_whisper_worker as w
from modules.ZoeVoiceGen.voxlock_asr_benchmark import ID


class WorkerTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.directory=self.root/'model';self.directory.mkdir()
        self.data={'schema_version':1,'files':{},'packages':{n:'1.0' for n in w.PACKAGES}}
        for name in w.REQUIRED|{'tokenizer.json','encoder_model.onnx_data'}:
            raw=name.encode();(self.directory/name).write_bytes(raw);self.data['files'][name]=hashlib.sha256(raw).hexdigest()
        self.manifest=self.root/'manifest.json';self.save()
        self.audio=self.root/'input.wav';self.wav(1000)
        self.engine=Mock();self.engine.model.encoder.session.get_providers.return_value=['CPUExecutionProvider']
        self.engine.model.decoder.session.get_providers.return_value=['CPUExecutionProvider']
        self.engine.model.generation_config=SimpleNamespace(do_sample=True,num_beams=4,num_return_sequences=2)
        self.engine.transcribe.return_value={'text':' hello '}
        self.factory=Mock(return_value=self.engine)
        self.addCleanup(patch.stopall)
        patch.object(w.metadata,'version',return_value='1.0').start()
        patch('zoeos_integration.zoespeech_onnx.OnnxWhisper',self.factory).start()
    def save(self):
        self.manifest.write_text(json.dumps(self.data));self.digest=hashlib.sha256(self.manifest.read_bytes()).hexdigest()
    def wav(self,value,rate=16000):
        with wave.open(str(self.audio),'wb') as f:
            f.setnchannels(1);f.setsampwidth(2);f.setframerate(rate);f.writeframes(np.full(rate,value,dtype='<i2').tobytes())
    def run_worker(self):return w.transcribe(self.directory,self.manifest,self.digest,self.audio)
    def test_exact_assets_and_greedy_profile(self):
        r=self.run_worker();self.assertTrue(ID.fullmatch(r['model']));self.assertEqual(r['text'],'hello')
        self.factory.assert_called_once_with(str(self.directory));args,kwargs=self.engine.transcribe.call_args
        self.assertEqual(kwargs,{'language':'en'});np.testing.assert_array_equal(args[0],np.full(16000,1000/32768,dtype=np.float32))
        c=self.engine.model.generation_config;self.assertFalse(c.do_sample);self.assertEqual((c.num_beams,c.num_return_sequences),(1,1))
    def test_silence(self):
        self.wav(0);self.run_worker();self.assertFalse(np.any(self.engine.transcribe.call_args.args[0]))
    def test_manifest_hash_mismatch(self):
        self.manifest.write_text('{}')
        with self.assertRaisesRegex(ValueError,'manifest_digest'):self.run_worker()
        self.factory.assert_not_called()
    def test_asset_hash_mismatch(self):
        (self.directory/'encoder_model.onnx_data').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'asset_digest'):self.run_worker()
        self.factory.assert_not_called()
    def test_extra_and_missing_assets(self):
        extra=self.directory/'extra.json';extra.write_text('{}')
        with self.assertRaisesRegex(ValueError,'file_set'):self.run_worker()
        extra.unlink();(self.directory/'decoder_model.onnx').unlink()
        with self.assertRaisesRegex(ValueError,'file_set'):self.run_worker()
    def test_symlink(self):
        p=self.directory/'tokenizer.json';target=self.root/'tokenizer.json';p.rename(target);p.symlink_to(target)
        with self.assertRaisesRegex(ValueError,'asset_path'):self.run_worker()
    def test_runtime_version(self):
        self.data['packages']['onnxruntime']='2.0';self.save()
        with self.assertRaisesRegex(ValueError,'runtime_version'):self.run_worker()
        self.factory.assert_not_called()
    def test_cpu_provider(self):
        self.engine.model.decoder.session.get_providers.return_value=['CUDAExecutionProvider','CPUExecutionProvider']
        with self.assertRaisesRegex(ValueError,'cpu_only'):self.run_worker()
        self.engine.transcribe.assert_not_called()
    def test_wrong_rate_and_bad_output(self):
        self.wav(1000,8000)
        with self.assertRaises(ValueError):self.run_worker()
        self.factory.assert_not_called();self.wav(1000);self.engine.transcribe.return_value={'text':None}
        with self.assertRaisesRegex(ValueError,'invalid_whisper_output'):self.run_worker()
    def test_size_bound(self):
        with patch.object(w,'MAX_TOTAL',1):
            with self.assertRaisesRegex(ValueError,'size'):self.run_worker()
        self.factory.assert_not_called()

if __name__=='__main__':unittest.main()
