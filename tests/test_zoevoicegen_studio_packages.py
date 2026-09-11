"""Malformed metadata must be rejected before any voice weights are loaded."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from modules.ZoeVoiceGen.studio.portable import inspect, FORMAT
from modules.ZoeVoiceGen.studio.store import Store


class MalformedPackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = Store(self.root / 'store')

    def tearDown(self):
        self.temp.cleanup()

    def package(self, profile, checkpoint=None, checksums=None):
        files = {'profile.json': json.dumps(profile).encode()}
        if checkpoint is not None:
            files.update({'checkpoint.json': json.dumps(checkpoint).encode(), 'model.safetensors': b'not loaded'})
        sums = {k: hashlib.sha256(v).hexdigest() for k, v in files.items()} if checksums is None else checksums
        path = self.root / 'invalid.zvoice'
        with zipfile.ZipFile(path, 'w') as archive:
            for key, value in files.items():
                archive.writestr(key, value)
            archive.writestr('SHA256SUMS.json', json.dumps(sums))
        return path

    def test_metadata_profile_array(self):
        with self.assertRaises(ValueError):
            self.store.import_profile(self.package([]))

    def test_metadata_checksums_array(self):
        with self.assertRaises(ValueError):
            self.store.import_profile(self.package({}, checksums=[]))

    def test_voice_profile_array(self):
        with self.assertRaises(ValueError):
            inspect(self.package([], {}))

    def test_voice_checkpoint_array(self):
        with self.assertRaises(ValueError):
            inspect(self.package({'format': FORMAT}, []))

    def test_voice_config_array(self):
        with self.assertRaises(ValueError):
            inspect(self.package({'format': FORMAT}, {'config': []}))

    def test_voice_checksums_array(self):
        with self.assertRaises(ValueError):
            inspect(self.package({'format': FORMAT}, {}, checksums=[]))

    def test_name_requires_text(self):
        for value in [None, [], {}, 42, True]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.store.create(value, True)


if __name__ == '__main__':
    unittest.main()
