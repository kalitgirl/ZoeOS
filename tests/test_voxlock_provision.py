import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from modules.ZoeVoiceGen import voxlock_provision as p


class ProvisionTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
        self.src=self.root/'source';self.src.mkdir();self.dst=self.root/'installed'
        self.hashes=[]
        for name in p.FILES:
            raw=name.encode();(self.src/name).write_bytes(raw);self.hashes.append(hashlib.sha256(raw).hexdigest())
    def install(self): return p.provision(self.dst,self.hashes,source=self.src)
    def clean(self):
        self.assertFalse(self.dst.exists());self.assertEqual(sorted(x.name for x in self.root.iterdir()),['source'])
    def test_local_import(self):
        with patch.object(p,'_download') as get:
            r=self.install();get.assert_not_called()
        self.assertFalse(r['production_ready']);self.assertFalse(r['inference_tested'])
        self.assertEqual(json.loads((self.dst/'provision.json').read_text()),r)
        self.assertEqual(p.verify_models(self.dst,self.hashes),self.dst)
    def test_explicit_download(self):
        with patch.object(p,'_download',side_effect=lambda n,c:self.src/n) as get:
            r=p.provision(self.dst,self.hashes,download=True)
        self.assertEqual(get.call_count,2);self.assertEqual(r['source'],'download')
    def test_failed_second_file_rolls_back(self):
        (self.src/p.FILES[1]).write_bytes(b'wrong')
        with self.assertRaisesRegex(ValueError,'digest'): self.install()
        self.clean()
    def test_missing_file(self):
        (self.src/p.FILES[1]).unlink()
        with self.assertRaises(ValueError):self.install()
        self.clean()
    def test_network_failure(self):
        with patch.object(p,'_download',side_effect=[self.src/p.FILES[0],OSError('network')]):
            with self.assertRaises(OSError):p.provision(self.dst,self.hashes,download=True)
        self.clean()
    def test_existing_destination(self):
        self.dst.mkdir();(self.dst/'keep').write_text('keep')
        with self.assertRaises(FileExistsError):self.install()
        self.assertEqual((self.dst/'keep').read_text(),'keep')
    def test_no_implicit_network(self):
        with patch.object(p,'_download') as get:
            with self.assertRaises(ValueError):p.provision(self.dst,self.hashes)
            with self.assertRaises(ValueError):p.provision(self.dst,self.hashes,source=self.src,download=True)
            get.assert_not_called()
        self.clean()
    def test_invalid_digest_preflight(self):
        with patch.object(p,'_download') as get:
            with self.assertRaises(ValueError):p.provision(self.dst,['bad','bad'],download=True)
            get.assert_not_called()
        self.clean()
    def test_oversize(self):
        with patch.object(p,'MAX_MODEL_BYTES',1):
            with self.assertRaisesRegex(ValueError,'too_large'):self.install()
        self.clean()
    def test_cooperative_lock(self):
        lock=self.root/'.installed.provision.lock';lock.mkdir()
        with self.assertRaises(FileExistsError):self.install()
        self.assertTrue(lock.is_dir());self.assertFalse(self.dst.exists())


if __name__=='__main__': unittest.main()
