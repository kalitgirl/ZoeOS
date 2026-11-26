import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import wave
from modules.ZoeVoiceGen import voxlock_preflight as p


class PreflightTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.hashes = []
        for name in p.FILES:
            raw = name.encode(); (self.root/name).write_bytes(raw)
            self.hashes.append(hashlib.sha256(raw).hexdigest())
        self.mix = self.root/'mix.wav'; self.enroll = self.root/'enroll.wav'
        self.wav(self.mix,1,1); self.wav(self.enroll,5,2)
        self.rows = [SimpleNamespace(path=f'{p.SUBFOLDER}/{name}',size=4,
                     lfs=SimpleNamespace(size=4,sha256=h)) for name,h in zip(p.FILES,self.hashes)]
        self.meta = dict(ok=True,operation='voice_isolation',model=p.MODEL,model_sha256=dict(zip(p.FILES,self.hashes)),
                         target_speaker_extraction=True,research_only=True,production_ready=False)
        self.temp = None

    def wav(self,path,seconds,value):
        with wave.open(str(path),'wb') as w:
            w.setnchannels(1);w.setsampwidth(2);w.setframerate(p.RATE)
            w.writeframes(value.to_bytes(2,'little',signed=True)*p.RATE*seconds)

    def discover(self):
        with patch('huggingface_hub.HfApi.list_repo_tree',return_value=self.rows) as call:
            r=p.discover();call.assert_called_once_with(p.REPO,path_in_repo=p.SUBFOLDER,revision=p.REVISION,
                      recursive=False,repo_type='model',token=False);return r

    def worker(self,command,**kw):
        request=Path(command[command.index('--request')+1]);self.temp=request.parent
        data=json.loads(request.read_text());self.assertEqual(data['mode'],'target')
        self.assertFalse(data['keep_intermediates']);self.assertEqual(kw['timeout'],45)
        self.wav(Path(command[command.index('--output')+1]),1,0)
        kw['stdout'].write(json.dumps(self.meta).encode())

    def smoke(self):
        return p.smoke(self.root,self.hashes,self.mix,self.enroll)

    def test_metadata_exact_revision_and_unverified(self):
        r=self.discover();self.assertFalse(r['independently_verified']);self.assertEqual(set(r['files']),set(p.FILES))
    def test_missing_file_metadata(self):
        self.rows.pop()
        with self.assertRaises(ValueError):self.discover()
    def test_invalid_lfs_digest(self):
        self.rows[0].lfs.sha256='git-blob-not-lfs'
        with self.assertRaises(ValueError):self.discover()
    def test_size_mismatch(self):
        self.rows[0].lfs.size=5
        with self.assertRaises(ValueError):self.discover()
    def test_duplicate_metadata(self):
        self.rows.append(self.rows[0])
        with self.assertRaises(ValueError):self.discover()
    def test_smoke_report_and_cleanup(self):
        with patch.object(p.subprocess,'run',side_effect=self.worker):r=self.smoke()
        self.assertEqual(r['state'],'inference_smoke_completed');self.assertTrue(r['output_silent'])
        self.assertFalse(r['quality_measured']);self.assertFalse(r['production_ready']);self.assertFalse(self.temp.exists())
    def test_wrong_model_digest_rejected(self):
        self.meta['model_sha256']={}
        with patch.object(p.subprocess,'run',side_effect=self.worker):
            with self.assertRaises(ValueError):self.smoke()
        self.assertFalse(self.temp.exists())
    def test_timeout_not_pass(self):
        with patch.object(p.subprocess,'run',side_effect=subprocess.TimeoutExpired('worker',45)):
            with self.assertRaises(subprocess.TimeoutExpired):self.smoke()
    def test_bad_local_model_no_execution(self):
        (self.root/p.FILES[0]).write_bytes(b'bad')
        with patch.object(p.subprocess,'run') as run:
            with self.assertRaises(ValueError):self.smoke()
            run.assert_not_called()
    def test_silent_enrollment_no_execution(self):
        self.wav(self.enroll,5,0)
        with patch.object(p.subprocess,'run') as run:
            with self.assertRaises(ValueError):self.smoke()
            run.assert_not_called()


if __name__=='__main__':unittest.main()
