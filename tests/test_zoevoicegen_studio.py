"""Fast module and HTTP contract tests. No pretrained models or network downloads."""
from __future__ import annotations
import base64
from contextlib import contextmanager
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib import request, error
import uuid
import zipfile
import wave
import struct

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from modules.ZoeVoiceGen.studio.store import Store, MAX_FILE, atomic_json, resolve_engine
from modules.ZoeVoiceGen.studio.service import Studio
from modules.ZoeVoiceGen.studio.http import make_handler
from modules.ZoeVoiceGen.studio.portable import inspect as inspect_package


class Runner:
    def __init__(self, root):
        self.runtime_root = root
        self.audio_root = root / 'audio'
        self.provenance_root = root / 'provenance'
    def health(self):
        return {'ok': False, 'operations': {'native_tts': {'ready': False}}}


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = Store(self.root)
        self.profile = self.store.create('Test voice', True)
    def tearDown(self): self.temp.cleanup()
    def upload(self, raw=b'not-a-real-wave'):
        up = self.store.begin(self.profile['id'], 'source.wav', len(raw))
        self.store.chunk(up['upload_id'], 0, base64.b64encode(raw).decode())
        with patch('modules.ZoeVoiceGen.studio.store.probe_audio', return_value={'seconds': 2, 'sample_rate': 16000, 'channels': 1}):
            return self.store.commit(up['upload_id'])
    def test_authorisation_required(self):
        for value in [False, None, 'true', 1]:
            with self.assertRaises(ValueError): self.store.create('Voice', value)
    def test_bad_name_rejected(self):
        for value in ['', 'x'*81, 'bad\nname']:
            with self.assertRaises(ValueError): self.store.create(value, True)
    def test_profile_persisted(self):
        other = Store(self.root)
        self.assertEqual(other.load(self.profile['id'])['name'], 'Test voice')
    def test_active_selection_persisted(self):
        self.store.select(self.profile['id'])
        self.assertEqual(Store(self.root).active_id(), self.profile['id'])
    def test_path_traversal_rejected(self):
        for value in ['../outside', '/tmp/test', 'x'*32, None]:
            with self.assertRaises(ValueError): self.store.load(value)
    def test_file_limits(self):
        for size in [0, -1, MAX_FILE+1, True, '100']:
            with self.assertRaises(ValueError): self.store.begin(self.profile['id'], 'a.wav', size)
    def test_executable_upload_rejected(self):
        for name in ['a.py', 'a.pth', 'a.pt', 'a.exe', 'a.json']:
            with self.assertRaises(ValueError): self.store.begin(self.profile['id'], name, 10)
    def test_chunk_order(self):
        up = self.store.begin(self.profile['id'], 'a.wav', 2)
        with self.assertRaises(ValueError): self.store.chunk(up['upload_id'], 1, 'eA==')
        self.store.chunk(up['upload_id'], 0, 'eA==')
        with self.assertRaises(ValueError): self.store.chunk(up['upload_id'], 0, 'eA==')
    def test_invalid_base64_rejected(self):
        up = self.store.begin(self.profile['id'], 'a.wav', 2)
        with self.assertRaises(ValueError): self.store.chunk(up['upload_id'], 0, 'not base64!')
    def test_overflow_rejected(self):
        up = self.store.begin(self.profile['id'], 'a.wav', 1)
        with self.assertRaises(ValueError): self.store.chunk(up['upload_id'], 0, 'eHg=')
    def test_incomplete_upload_not_committed(self):
        up = self.store.begin(self.profile['id'], 'a.wav', 2)
        with self.assertRaises(ValueError): self.store.commit(up['upload_id'])
    def test_checksum_mismatch_rejected(self):
        up = self.store.begin(self.profile['id'], 'a.wav', 1)
        self.store.chunk(up['upload_id'], 0, 'eA==')
        with self.assertRaises(ValueError): self.store.commit(up['upload_id'], '0'*64)
    def test_cancel_removes_temporary_audio(self):
        up = self.store.begin(self.profile['id'], 'a.wav', 1)
        self.store.cancel_upload(up['upload_id'])
        self.assertFalse(list((self.root/'uploads').iterdir()))
    def test_duplicate_recording_is_skipped(self):
        self.upload(); result=self.upload()
        self.assertTrue(result['duplicate'])
        self.assertEqual(len(self.store.load(self.profile['id'])['samples']),1)
    def test_tampered_source_rejected(self):
        sample=self.upload()['sample']
        path=self.store.sample_path(self.profile['id'],sample['id']);path.write_bytes(b'tampered')
        with self.assertRaises(ValueError): self.store.sample_path(self.profile['id'],sample['id'])
    def test_remove_sample_deletes_recording(self):
        sample=self.upload()['sample'];path=self.store.sample_path(self.profile['id'],sample['id'])
        self.store.remove_sample(self.profile['id'],sample['id'])
        self.assertFalse(path.exists())
    def test_untrained_package_roundtrip(self):
        package=self.root/'voice.zvoice';package.write_bytes(self.store.export_profile(self.profile['id']))
        result=self.store.import_profile(package)
        self.assertEqual(result['profile']['state'],'untrained')
        self.assertFalse(result['profile']['checkpoints'])
    def test_package_contains_no_recordings(self):
        self.upload(b'PRIVATE AUDIO BYTES')
        raw=self.store.export_profile(self.profile['id'])
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            self.assertEqual(set(z.namelist()),{'profile.json','SHA256SUMS.json'})
            self.assertNotIn('PRIVATE AUDIO BYTES',z.read('profile.json').decode())
    def test_package_zip_slip_rejected(self):
        package=self.root/'bad.zvoice'
        with zipfile.ZipFile(package,'w') as z: z.writestr('../escape.py','code')
        with self.assertRaises(ValueError): self.store.import_profile(package)
        self.assertFalse((self.root.parent/'escape.py').exists())
    def test_legacy_pickle_package_rejected(self):
        package=self.root/'bad.zvoice'
        with zipfile.ZipFile(package,'w') as z: z.writestr('profile.json','{}');z.writestr('model.pt',b'pickle')
        with self.assertRaises(ValueError): self.store.import_profile(package)
    def test_data_only_package_rejects_bad_architecture(self):
        package=self.root/'bad.zvoice'
        files={'profile.json':json.dumps({'format':'zoevoicegen.studio.voice.v1'}).encode(),
               'checkpoint.json':json.dumps({'config':{'content_dim':999999999}}).encode(),'model.safetensors':b'bad'}
        sums={k:hashlib.sha256(v).hexdigest() for k,v in files.items()}
        with zipfile.ZipFile(package,'w') as z:
            for k,v in files.items():z.writestr(k,v)
            z.writestr('SHA256SUMS.json',json.dumps(sums))
        with self.assertRaisesRegex(ValueError,'architecture'): inspect_package(package)


class JobTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.studio=Studio(ROOT/'modules/ZoeVoiceGen',self.root,Runner(self.root))
        self.profile=self.studio.store.create('Test',True)
        self.doctor=patch.object(self.studio,'doctor',return_value={'ready':True,'blockers':[]});self.doctor.start()
    def tearDown(self):self.doctor.stop();self.studio.close();self.temp.cleanup()
    def test_two_recordings_required(self):self.assertIn('two_separate_recordings_required',self.studio.preflight(self.profile['id'])['blockers'])
    def test_epoch_and_batch_limits(self):
        report=self.studio.preflight(self.profile['id'],1000,500)
        self.assertIn('epochs_must_be_1_to_200',report['blockers']);self.assertIn('batch_size_must_be_1_to_4',report['blockers'])
    def test_confirmation_required(self):
        with self.assertRaisesRegex(ValueError,'confirm_'):self.studio.start(self.profile['id'],1,1,confirmed=False,clean_voice_confirmed=True)
    def test_no_checkpoint_no_conversion(self):
        with self.assertRaisesRegex(ValueError,'no_trained_checkpoint'):self.studio.convert(self.profile['id'],self.root/'fake.wav')
    def test_wrong_profile_checkpoint_not_selectable(self):
        with self.assertRaises(ValueError):self.studio.select_checkpoint(self.profile['id'],uuid.uuid4().hex)
    def test_selected_untrained_profile_not_ready(self):
        self.studio.store.select(self.profile['id']);self.assertFalse(self.studio.voice_health()['operations']['voice_conversion']['ready'])
    def test_selected_checkpoint_survives_restart_and_rejects_tamper(self):
        checkpoint_id = uuid.uuid4().hex
        work = self.studio.workdir(checkpoint_id)
        work.mkdir(parents=True)
        path = work / 'checkpoint.pt'
        path.write_bytes(b'synthetic checkpoint fixture')
        self.profile.update(checkpoints=[{'id':checkpoint_id, 'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}],
                            selected_checkpoint=checkpoint_id)
        self.studio.store.save(self.profile)
        self.studio.store.select(self.profile['id'])
        other = Studio(ROOT/'modules/ZoeVoiceGen', self.root, Runner(self.root))
        try:
            with patch.object(other, 'doctor', return_value={'ready':True}):
                status = other.voice_health()['operations']['voice_conversion']
                self.assertTrue(status['ready'])
                self.assertEqual(status['checkpoint_id'], checkpoint_id)
                path.write_bytes(b'changed')
                status = other.voice_health()['operations']['voice_conversion']
                self.assertFalse(status['ready'])
                self.assertEqual(status['blockers'], ['checkpoint_integrity_failed'])
                with self.assertRaisesRegex(ValueError, 'checkpoint_integrity_failed'):
                    other.convert(self.profile['id'], self.root/'unused.wav')
        finally:
            other.close()
    def test_selected_speech_uses_verified_checkpoint_and_final_artifact(self):
        checkpoint_id = uuid.uuid4().hex
        work = self.studio.workdir(checkpoint_id)
        work.mkdir(parents=True)
        path = work / 'checkpoint.pt'
        path.write_bytes(b'synthetic checkpoint fixture')
        checksum = hashlib.sha256(path.read_bytes()).hexdigest()
        self.profile.update(checkpoints=[{'id':checkpoint_id, 'sha256':checksum}],
                            selected_checkpoint=checkpoint_id)
        self.studio.store.save(self.profile)
        source = self.root/'source.wav'
        source.write_bytes(b'fixture')
        final = self.root/'final.wav'
        with wave.open(str(final), 'wb') as out:
            out.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
            out.writeframes(bytes(320*2) + struct.pack('<h', 10000)*320 + bytes(320*2))
        with patch.object(self.studio, 'doctor', return_value={'ready':True}), \
             patch.object(self.studio.runner, 'synthesize', create=True, return_value={'ok':True,'artifact_id':'source'}) as synth, \
             patch.object(self.studio.runner, 'artifact_path', create=True, side_effect={'source':source,'final':final}.__getitem__), \
             patch.object(self.studio, 'convert', return_value={'ok':True,'artifact_id':'final','audio_url':'/api/voice/audio?artifact_id=final'}) as convert:
            result = self.studio.synthesize_selected(self.profile['id'], 'Hello Zoe')
            synth.assert_called_once_with('Hello Zoe', mode='native_tts', mark_synthetic=None)
            convert.assert_called_once_with(self.profile['id'], source, expected_checkpoint=(checkpoint_id, checksum),
                                            preserve_source_dynamics=True)
            self.assertEqual(result['artifact_id'], 'final')
            self.assertEqual(result['source_artifact_id'], 'source')
            self.assertFalse(result['fallback'])
            self.assertFalse(result['phoneme_alignment'])
            self.assertEqual(result['jaw_envelope_status'], 'ready')
            self.assertEqual(result['jaw_envelope']['values'][0], 0)
            self.assertGreater(result['jaw_envelope']['values'][1], .5)
            self.assertEqual(result['jaw_envelope']['values'][2], 0)
            path.write_bytes(b'corrupted')
            with self.assertRaisesRegex(ValueError, 'checkpoint_integrity_failed'):
                self.studio.synthesize_selected(self.profile['id'], 'Hello Zoe')
            synth.assert_called_once()
    def test_cancel_queued_job(self):
        job={'id':uuid.uuid4().hex,'profile_id':self.profile['id'],'state':'queued'};self.studio.save_job(job)
        self.assertEqual(self.studio.cancel(job['id'])['state'],'cancelled')
    def test_interrupted_job_never_auto_promoted(self):
        job={'id':uuid.uuid4().hex,'profile_id':self.profile['id'],'state':'training'};self.studio.save_job(job)
        other=Studio(ROOT/'modules/ZoeVoiceGen',self.root,Runner(self.root))
        self.assertEqual(other.job(job['id'])['state'],'interrupted');other.close()
    def test_real_release_reconstructs_and_checksums(self):
        engine=resolve_engine(ROOT/'modules/ZoeVoiceGen',self.root)
        self.assertTrue((engine/'train_vc.py').is_file())
    def test_corrupt_release_not_accepted(self):
        module=self.root/'module';(module/'release').mkdir(parents=True)
        atomic_json(module/'CURRENT.json',{'release_path':'release','archive_parts_glob':'part*','archive_sha256':'0'*64,'entrypoint':'backend.py'})
        (module/'release/part0').write_text(base64.b64encode(b'wrong').decode())
        with self.assertRaisesRegex(ValueError,'checksum'):resolve_engine(module,self.root/'cache')


class HTTPTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.studio=Studio(ROOT/'modules/ZoeVoiceGen',self.root,Runner(self.root))
        class Base(BaseHTTPRequestHandler):
            def do_GET(self):self.send_response(418);self.end_headers()
            def do_POST(self):self.send_response(418);self.end_headers()
            def log_message(self,*args):pass
        class Runtime:pass
        handler=make_handler(Base,self.studio,Runtime(),self.root)
        self.server=ThreadingHTTPServer(('127.0.0.1',0),handler)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.url='http://127.0.0.1:'+str(self.server.server_port)
        self.token=self.get('/api/voice/studio/state')['token']
    def tearDown(self):self.server.shutdown();self.server.server_close();self.thread.join();self.studio.close();self.temp.cleanup()
    def get(self,path):
        with request.urlopen(self.url+path) as r:return json.load(r)
    def post(self,path,body,**headers):
        h={'Content-Type':'application/json','X-Zoe-Studio-Token':self.token,**headers}
        req=request.Request(self.url+path,data=json.dumps(body).encode(),headers=h)
        with request.urlopen(req) as r:return json.load(r)
    def test_create_profile_through_api(self):self.assertEqual(self.post('/api/voice/studio/profiles/create',{'name':'API Voice','authorised':True})['profile']['name'],'API Voice')
    def test_clear_selection_restores_default(self):
        p=self.studio.store.create('Selected voice',True);self.studio.store.select(p['id'])
        self.post('/api/voice/studio/profiles/clear',{})
        self.assertIsNone(self.studio.store.active_id())
    def test_profile_conversion_does_not_ignore_reference(self):
        p=self.studio.store.create('Selected voice',True);self.studio.store.select(p['id'])
        with self.assertRaises(error.HTTPError) as context:self.post('/api/voice/convert',{'source_audio':'unused','target_reference':'unused'})
        self.assertEqual(context.exception.code,400)
    def test_corrupt_selection_blocks_conversion_and_can_be_cleared(self):
        (self.studio.store.root/'selection.json').write_text('{broken')
        with self.assertRaises(error.HTTPError) as context:
            self.post('/api/voice/convert', {'source_audio':'unused'})
        self.assertEqual(context.exception.code, 409)
        with self.assertRaises(error.HTTPError) as health:
            self.get('/api/voice/health')
        self.assertEqual(health.exception.code, 503)
        self.assertEqual(json.load(health.exception)['operations']['voice_conversion']['selection_state'], 'blocked')
        state = self.get('/api/voice/studio/state')
        self.assertEqual(state['selection_error'], 'invalid_voice_selection')
        self.assertEqual(state['token'], self.token)
        self.post('/api/voice/studio/profiles/clear', {})
        self.assertIsNone(self.studio.store.active_id())
    def test_conversion_pins_selection_once(self):
        first = self.studio.store.create('First voice', True)
        second = self.studio.store.create('Second voice', True)
        source = self.root/'fixture.wav'
        with patch.object(self.studio.store, 'active_id', side_effect=[first['id'], second['id']]) as selected, \
             patch.object(self.server.RequestHandlerClass, 'staged_source', return_value=source), \
             patch.object(self.studio, 'convert', return_value={'ok':True}) as convert:
            self.assertTrue(self.post('/api/voice/convert', {'source_audio':'fixture'})['ok'])
            selected.assert_called_once()
            convert.assert_called_once_with(first['id'], source)
    def test_selected_tts_routes_to_profile_and_never_falls_back(self):
        profile = self.studio.store.create('Selected voice', True)
        self.studio.store.select(profile['id'])
        with patch.object(self.studio, 'synthesize_selected', return_value={'ok':True,'artifact_id':'final'}) as synth:
            result = self.post('/api/voice/tts', {'text':'Hello Zoe','mode':'native_tts'})
            self.assertEqual(result['artifact_id'], 'final')
            synth.assert_called_once_with(profile['id'], 'Hello Zoe', mark_synthetic=None)
        with patch.object(self.studio, 'synthesize_selected', side_effect=RuntimeError('conversion_engine_not_ready')):
            with self.assertRaises(error.HTTPError) as context:
                self.post('/api/voice/tts', {'text':'Hello Zoe'})
            self.assertEqual(context.exception.code, 503)
            self.assertIs(json.load(context.exception)['fallback'], False)
        self.post('/api/voice/studio/profiles/clear', {})
        with self.assertRaises(error.HTTPError) as context:
            self.post('/api/voice/tts', {'text':'Hello Zoe'})
        self.assertEqual(context.exception.code, 418)
    def test_invalid_csrf_token_rejected(self):
        with self.assertRaises(error.HTTPError) as context:self.post('/api/voice/studio/profiles/create',{'name':'Voice','authorised':True},**{'X-Zoe-Studio-Token':'bad'})
        self.assertEqual(context.exception.code,403)
    def test_cross_origin_request_rejected(self):
        with self.assertRaises(error.HTTPError) as context:self.post('/api/voice/studio/profiles/create',{'name':'Voice','authorised':True},Origin='https://untrusted.example')
        self.assertEqual(context.exception.code,403)
    def test_existing_routes_delegated(self):
        with self.assertRaises(error.HTTPError) as context:self.get('/api/existing')
        self.assertEqual(context.exception.code,418)
    def test_non_object_json_rejected(self):
        with self.assertRaises(error.HTTPError) as context:self.post('/api/voice/studio/profiles/create',[])
        self.assertEqual(context.exception.code,400)
    def test_studio_assets_served(self):
        with request.urlopen(self.url+'/web/voice-studio.js') as r:self.assertIn(b'ZoeVoiceStudio',r.read())
    def test_missing_preview_not_reported_success(self):
        with self.assertRaises(error.HTTPError):self.get('/api/voice/studio/preview?job_id='+uuid.uuid4().hex)


if __name__=='__main__': unittest.main()
