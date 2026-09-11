"""Focused regression coverage for the six M1 review findings."""
from __future__ import annotations
import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib import request, error
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from modules.ZoeVoiceGen.studio.service import Studio
from modules.ZoeVoiceGen.studio.store import Store, atomic_json, cleanup_prepared
from modules.ZoeVoiceGen.studio.http import make_handler
from modules.ZoeVoiceGen.studio.lifecycle import launch_worker, release_worker, wait_for_worker_release
from modules.ZoeVoiceGen.studio import worker


class Runner:
    def health(self):
        return {'ok': False, 'operations': {'native_tts': {'ready': False}}}


class ReviewStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.studio = Studio(ROOT/'modules/ZoeVoiceGen', self.root, Runner())
        self.profile = self.studio.store.create('Existing profile', True)

    def tearDown(self):
        self.studio.close()
        self.temp.cleanup()

    def test_sample_removal_purges_old_prepared_copies_and_features(self):
        store = self.studio.store
        upload = store.begin(self.profile['id'], 'sample.wav', 4)
        store.chunk(upload['upload_id'], 0, base64.b64encode(b'WAVE').decode())
        with patch('modules.ZoeVoiceGen.studio.store.probe_audio', return_value={'seconds': 2, 'sample_rate': 16000, 'channels': 1}):
            sample = store.commit(upload['upload_id'])['sample']
        for state in ('completed', 'failed', 'cancelled'):
            job = {'id': uuid.uuid4().hex, 'profile_id': self.profile['id'], 'state': state}
            self.studio.save_job(job)
            prepared = self.studio.workdir(job['id'])/'prepared'
            prepared.mkdir()
            for name in ('copy.clean.wav', 'clip.wav', 'clip.features.npz'):
                (prepared/name).write_bytes(b'private derived data')
        store.remove_sample(self.profile['id'], sample['id'])
        self.assertFalse(list(store.root.glob('jobs/*/prepared')))
        self.assertFalse(store.load(self.profile['id'])['samples'])

    def test_startup_removes_old_derivatives_after_interruption(self):
        job = {'id': uuid.uuid4().hex, 'profile_id': self.profile['id'], 'state': 'training'}
        self.studio.save_job(job)
        work = self.studio.workdir(job['id'])
        (work/'prepared').mkdir()
        (work/'prepared/private.wav').write_bytes(b'private')
        other = Studio(ROOT/'modules/ZoeVoiceGen', self.root, Runner())
        try:
            self.assertEqual(other.job(job['id'])['state'], 'interrupted')
            self.assertFalse((work/'prepared').exists())
        finally:
            other.close()

    def test_live_worker_prevents_startup_from_clearing_active_state(self):
        job = {'id': uuid.uuid4().hex, 'profile_id': self.profile['id'], 'state': 'training'}
        self.studio.save_job(job)
        with patch('modules.ZoeVoiceGen.studio.service.wait_for_worker_release', side_effect=ValueError('prior_training_worker_still_active')):
            with self.assertRaisesRegex(ValueError, 'still_active'):
                Studio(ROOT/'modules/ZoeVoiceGen', self.root, Runner())
        self.assertEqual(self.studio.job(job['id'])['state'], 'training')

    def test_cleanup_keeps_checkpoint_and_generated_preview(self):
        work = self.root/'work'; (work/'prepared').mkdir(parents=True)
        for name in ('checkpoint.pt','preview.wav','train.jsonl','validation.jsonl'):
            (work/name).write_bytes(b'test')
        cleanup_prepared(work)
        self.assertTrue((work/'checkpoint.pt').exists())
        self.assertTrue((work/'preview.wav').exists())
        self.assertFalse((work/'train.jsonl').exists())
        self.assertFalse((work/'validation.jsonl').exists())

    def assert_import_rollback(self, failure):
        source = self.root/'bad.zvoice'
        with zipfile.ZipFile(source, 'w') as z:
            z.writestr('model.safetensors', b'handled by test worker')
        self.studio.store.select(self.profile['id'])
        def fake_worker(command, **kwargs):
            work = Path(command[command.index('--work') + 1])
            (work/'checkpoint.pt').write_bytes(b'validated-test-checkpoint')
            (work/'import.json').write_text(json.dumps({'epoch': 1}))
            return SimpleNamespace(returncode=0)
        original_save = self.studio.store.save
        calls = 0
        def failing_save(profile):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError('metadata write failed')
            return original_save(profile)
        target = patch.object(self.studio.store, 'save', side_effect=failing_save) if failure == 'profile' else patch.object(self.studio, 'save_job', side_effect=OSError('job write failed'))
        with patch('modules.ZoeVoiceGen.studio.portable.inspect', return_value=({'name':'Imported'}, {}, b'')), patch('modules.ZoeVoiceGen.studio.service.resolve_engine', return_value=self.root), patch('modules.ZoeVoiceGen.studio.service.subprocess.run', side_effect=fake_worker), target:
            with self.assertRaises(OSError):
                self.studio.import_profile(source)
        self.assertEqual([p['id'] for p in self.studio.store.list_profiles()], [self.profile['id']])
        self.assertEqual(self.studio.store.active_id(), self.profile['id'])
        self.assertEqual(list((self.studio.store.root/'jobs').glob('*')), [])

    def test_import_profile_save_failure_rolls_back(self):
        self.assert_import_rollback('profile')

    def test_import_job_save_failure_rolls_back(self):
        self.assert_import_rollback('job')

    def test_conversion_cleans_source_before_inference(self):
        work = self.root/'convert'; work.mkdir()
        checkpoint = work/'checkpoint.pt'; checkpoint.write_bytes(b'known-checkpoint')
        calls = []
        class Isolation:
            def __init__(self, cfg):
                if cfg['mode'] != 'cleanup' or not cfg['cleanup']:
                    raise AssertionError('engineering conversion must clean without auto-downloading separation weights')
                self.cfg = cfg
            def isolate(self, source, destination):
                calls.append(('isolate', str(source), Path(destination)))
                Path(destination).write_bytes(b'cleaned')
        class Converter:
            def __init__(self, *args, **kwargs):
                pass
            def convert(self, source, destination):
                calls.append(('convert', Path(source), Path(destination)))
                self.assertion = Path(source).read_bytes() == b'cleaned'
                if not self.assertion:
                    raise AssertionError('unprocessed audio reached converter')
        fake_np = SimpleNamespace(isfinite=lambda values: SimpleNamespace(all=lambda: True), abs=lambda values: values, max=max)
        modules = {'numpy': fake_np, 'torch': SimpleNamespace(set_num_threads=lambda n: None),
                   'zoevoicegen.inference.vc': SimpleNamespace(VCConverter=Converter),
                   'zoevoicegen.audio.io': SimpleNamespace(load_audio=lambda *args: ([.1]*10,44100)),
                   'zoevoicegen.isolation': SimpleNamespace(IsolationConfig=lambda **kw: kw, VoiceIsolationPipeline=Isolation)}
        with patch.dict(sys.modules, modules):
            worker.convert({'checkpoint':str(checkpoint), 'checkpoint_sha256':worker.fingerprint(checkpoint), 'source':'original.wav', 'backend_config':{}}, work)
        self.assertEqual([c[0] for c in calls], ['isolate', 'convert'])
        self.assertEqual(calls[0][2], calls[1][1])


class ReviewHTTPTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.root = Path(self.temp.name)
        self.studio = Studio(ROOT/'modules/ZoeVoiceGen', self.root, Runner())
        class Base(BaseHTTPRequestHandler):
            def do_GET(self): self.send_response(418); self.end_headers()
            def do_POST(self): self.send_response(418); self.end_headers()
            def log_message(self,*args): pass
        self.server = ThreadingHTTPServer(('127.0.0.1',0), make_handler(Base,self.studio,object(),self.root))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True); self.thread.start()
        self.url = f'http://127.0.0.1:{self.server.server_port}'

    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join(); self.studio.close(); self.temp.cleanup()

    def call(self, path, headers=None, body=None):
        req = request.Request(self.url+path, headers=headers or {}, data=json.dumps(body).encode() if body is not None else None)
        try:
            with request.urlopen(req) as response: return response.status, json.load(response)
        except error.HTTPError as response:
            return response.code, json.load(response)

    def test_untrained_selected_profile_health_is_503(self):
        p=self.studio.store.create('Untrained',True);self.studio.store.select(p['id'])
        status,body=self.call('/api/voice/health')
        self.assertEqual(status,503);self.assertFalse(body['ok'])

    def test_healthy_merged_report_preserves_200(self):
        p=self.studio.store.create('Untrained',True);self.studio.store.select(p['id'])
        with patch.object(self.studio.runner,'health',return_value={'ok':True,'operations':{}}):
            self.assertEqual(self.call('/api/voice/health')[0],200)

    def test_rebinding_host_cannot_read_token(self):
        status,body=self.call('/api/voice/studio/state',{'Host':'rebind.example','Origin':'http://rebind.example','Sec-Fetch-Site':'same-origin'})
        self.assertEqual(status,403);self.assertNotIn('token',body)

    def test_rebinding_host_cannot_write_with_existing_token(self):
        token=self.call('/api/voice/studio/state')[1]['token']
        status,_=self.call('/api/voice/studio/profiles/create',{'Host':'rebind.example','Origin':'http://rebind.example','Sec-Fetch-Site':'same-origin','Content-Type':'application/json','X-Zoe-Studio-Token':token},{'name':'Bad','authorised':True})
        self.assertEqual(status,403);self.assertFalse(self.studio.store.list_profiles())

    def test_host_check_applies_without_origin_header(self):
        self.assertEqual(self.call('/api/voice/studio/state',{'Host':'rebind.example'})[0],403)

    def test_explicit_trusted_hostname_is_supported(self):
        with patch.dict(os.environ,{'ZOEVOICEGEN_STUDIO_ALLOWED_HOSTS':'studio.home'}):
            self.assertEqual(self.call('/api/voice/studio/state',{'Host':'studio.home','Origin':'http://studio.home'})[0],200)

    def test_malformed_host_is_rejected(self):
        for host in ('localhost:bad','evil@localhost','localhost/path'):
            with self.subTest(host=host):
                self.assertEqual(self.call('/api/voice/studio/state',{'Host':host})[0],403)


@unittest.skipUnless(os.name=='posix','Parent lifetime leases currently require POSIX')
class ParentLifetimeTests(unittest.TestCase):
    def test_parent_sigkill_terminates_worker_group_and_releases_lease(self):
        with tempfile.TemporaryDirectory() as tmp:
            work=Path(tmp)
            child=work/'child.py'
            child.write_text("import os,sys,time,json,subprocess\nfrom pathlib import Path\np=subprocess.Popen([sys.executable,'-c','import time; time.sleep(100)'])\nPath(sys.argv[1]).write_text(json.dumps([os.getpid(),p.pid]))\ntime.sleep(100)\n")
            parent=work/'parent.py'
            parent.write_text(f"import sys,time\nfrom pathlib import Path\nsys.path.insert(0,{str(ROOT)!r})\nfrom modules.ZoeVoiceGen.studio.lifecycle import launch_worker\np=launch_worker([sys.executable,{str(child)!r},{str(work/'children.json')!r}],Path({str(work)!r}))\nPath({str(work/'guard.txt')!r}).write_text(str(p.pid))\ntime.sleep(100)\n")
            process=subprocess.Popen([sys.executable,str(parent)])
            guard=None
            try:
                deadline=time.monotonic()+10
                while not (work/'children.json').exists():
                    if time.monotonic()>deadline: self.fail('test child did not start')
                    time.sleep(.025)
                guard=int((work/'guard.txt').read_text())
                with self.assertRaisesRegex(ValueError,'still_active'):
                    wait_for_worker_release(work,timeout=0)
                process.kill();process.wait(timeout=5)
                wait_for_worker_release(work,timeout=5)
                for pid in [guard,*json.loads((work/'children.json').read_text())]:
                    stat=subprocess.run(['ps','-o','stat=','-p',str(pid)],capture_output=True,text=True).stdout.strip()
                    self.assertTrue(not stat or stat.startswith('Z'),(pid,stat))
            finally:
                if process.poll() is None: process.kill();process.wait(timeout=5)
                if guard:
                    try: os.killpg(guard,signal.SIGKILL)
                    except ProcessLookupError: pass


if __name__=='__main__': unittest.main()
