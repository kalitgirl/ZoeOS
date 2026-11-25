import json
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch
import wave
from zoeos_integration import zoespeech_isolation as iso

# Simulated local worker exercises the real CLI/file transport, not a model.
WORKER = '''import json, os, pathlib, sys, wave
mode = os.environ['TEST_WORKER_MODE']
if '--health' in sys.argv:
    op = {'ready':True,'target_reference_supported':True}
    if mode != 'legacy':
        op.update(target_speaker_extraction_ready=True,offline_ready=True)
    if mode == 'offline_false': op['offline_ready'] = False
    print(json.dumps({'ok':True,'operations':{'voice_isolation':op}}))
    sys.exit(0)
request = pathlib.Path(sys.argv[sys.argv.index('--request')+1])
output = pathlib.Path(sys.argv[sys.argv.index('--output')+1])
p = json.loads(request.read_text())
pathlib.Path(os.environ['TEST_TRACE']).write_text(str(request.parent))
assert p['mode']=='target' and p['cleanup'] is False and p['keep_intermediates'] is False
assert pathlib.Path(p['target_reference']).is_file()
if mode == 'fail': sys.exit(2)
with wave.open(p['source_audio'],'rb') as src:
    frames=src.getnframes()
with wave.open(str(output),'wb') as out:
    out.setnchannels(1); out.setsampwidth(2); out.setframerate(8000 if mode=='wrong_rate' else 16000)
    out.writeframes((b'\\x00\\x00' if mode=='silent' else b'\\x02\\x00')*(frames-1 if mode=='short' else frames))
print(json.dumps({'ok':True,'operation':'voice_isolation','model':'other' if mode=='wrong_model' else 'approved-local', 'target_speaker_extraction': mode!='fallback'}))
'''


class IsolationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name); worker=self.root/'worker.py'; worker.write_text(WORKER)
        reference=self.root/'owner.wav'; iso._write_wav(reference,b'\x01\x00'*16000*5)
        self.trace=self.root/'trace'; self.pcm=b'\x01\x00'*16000
        self.env={'ZOEOS_SPEECH_TARGET_ISOLATION':'1','ZOEOS_SPEECH_ISOLATION_COMMAND':f'{sys.executable} {worker}',
                  'ZOEOS_SPEAKER_REFERENCE':str(reference),'ZOEOS_SPEECH_ISOLATION_MODEL':'approved-local',
                  'TEST_WORKER_MODE':'ok','TEST_TRACE':str(self.trace)}
        self.addCleanup(patch.stopall)
        patch.dict(os.environ,self.env,clear=True).start()
        patch.object(iso.zoespeech_speaker,'configuration',return_value={'enabled':True,'configured':True}).start()

    def mode(self,value): os.environ['TEST_WORKER_MODE']=value
    def rejected(self,code='target_isolation_failed'):
        with self.assertRaisesRegex(RuntimeError,code): iso.isolate(self.pcm)

    def test_real_cli_transport_and_cleanup(self):
        self.assertEqual(iso.isolate(self.pcm),b'\x02\x00'*16000)
        self.assertFalse(Path(self.trace.read_text()).exists())
        self.assertFalse(iso.configuration()['backend_readiness_verified'])

    def test_disabled_preserves_original(self):
        os.environ['ZOEOS_SPEECH_TARGET_ISOLATION']='0'
        self.assertIs(iso.isolate(self.pcm),self.pcm); self.assertFalse(self.trace.exists())

    def test_requires_speaker_filter(self):
        iso.zoespeech_speaker.configuration.return_value={'enabled':False,'configured':False}
        self.rejected('target_isolation_not_configured')

    def test_legacy_support_not_readiness(self):
        self.mode('legacy'); self.rejected('target_isolation_not_ready'); self.assertFalse(self.trace.exists())

    def test_no_offline_readiness(self):
        self.mode('offline_false'); self.rejected('target_isolation_not_ready')

    def test_worker_failure_removes_private_temp(self):
        self.mode('fail'); self.rejected(); self.assertFalse(Path(self.trace.read_text()).exists())
        self.mode('ok'); self.assertEqual(len(iso.isolate(self.pcm)),len(self.pcm))

    def test_invalid_output(self):
        for mode in ('wrong_rate','short','silent','wrong_model','fallback'):
            self.mode(mode); self.rejected(); self.assertFalse(Path(self.trace.read_text()).exists())

    def test_invalid_input_and_busy(self):
        for pcm in (b'',b'x',b'\0'*(iso.MAX_PCM+2)):
            with self.assertRaisesRegex(RuntimeError,'target_isolation_invalid_audio'): iso.isolate(pcm)
        with iso._LOCK:
            self.rejected('target_isolation_busy')

    def test_timeout_fails_closed_and_releases(self):
        import subprocess
        with patch.object(iso.subprocess,'run',side_effect=subprocess.TimeoutExpired('worker',10)):
            self.rejected()
        self.assertEqual(len(iso.isolate(self.pcm)),len(self.pcm))

    def test_asr_uses_only_isolated_audio_and_rechecks_speaker(self):
        # Use actual local transcription source with optional model modules mocked.
        import importlib
        from zoeos_integration import __path__ as package_path
        stubs={f'zoeos_integration.{name}':types.ModuleType(name) for name in
               ('zoespeech_onnx','zoespeech_prosody','zoespeech_vocabulary')}
        stubs['zoeos_integration.zoespeech_vocabulary'].decoder_options=lambda *a,**k:{}
        with patch.dict(sys.modules,stubs):
            local=importlib.import_module('zoeos_integration.zoespeech_local')
            try:
                model=Mock(); model.transcribe.return_value={'text':'hello'}
                isolated=b'\x02\x00'*16000
                config={'configured':True,'backend':'whisper','checkpoint':self.root/'model.pt','model':'base.en'}
                with patch.object(local,'configuration',return_value=config), \
                     patch.object(local.subprocess,'run',return_value=types.SimpleNamespace(stdout=self.pcm)), \
                     patch.object(iso,'isolate',return_value=isolated) as filter_audio, \
                     patch.object(local.zoespeech_speaker,'match') as match, \
                     patch.object(local,'_MODEL',model), \
                     patch.object(local,'_MODEL_KEY',('whisper',str(config['checkpoint'].resolve()))):
                    self.assertEqual(local.transcribe(b'audio')['text'],'hello')
                    filter_audio.assert_called_once_with(self.pcm); match.assert_called_once_with(isolated)
                    self.assertAlmostEqual(float(model.transcribe.call_args.args[0][0]),2/32768)
                    filter_audio.side_effect=RuntimeError('target_isolation_failed'); model.reset_mock(); match.reset_mock()
                    with self.assertRaisesRegex(RuntimeError,'target_isolation_failed'): local.transcribe(b'audio')
                    match.assert_not_called(); model.transcribe.assert_not_called()
            finally:
                sys.modules.pop('zoeos_integration.zoespeech_local',None)

if __name__=='__main__': unittest.main()
