import hashlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from modules.ZoeVoiceGen import whisper_native_provision as provision


class ProvisionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.dest = self.root / 'tiny.en.pt'
        self.raw = b'local test bytes'
        self.digest = hashlib.sha256(self.raw).hexdigest()

    def test_publish_verified_bytes(self):
        row = provision._publish(io.BytesIO(self.raw), self.dest, self.digest)
        self.assertEqual(self.dest.read_bytes(), self.raw)
        self.assertFalse(row['inference_executed'])
        self.assertEqual(list(self.root.iterdir()), [self.dest])

    def test_mismatch_leaves_no_file(self):
        with self.assertRaisesRegex(ValueError, 'digest_mismatch'):
            provision._publish(io.BytesIO(b'wrong'), self.dest, self.digest)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_existing_is_never_replaced(self):
        self.dest.write_bytes(b'existing')
        with self.assertRaises(FileExistsError):
            provision._publish(io.BytesIO(self.raw), self.dest, self.digest)
        self.assertEqual(self.dest.read_bytes(), b'existing')

    def test_size_bound(self):
        with patch.object(provision, 'MAX_BYTES', 2):
            with self.assertRaisesRegex(ValueError, 'too_large'):
                provision._publish(io.BytesIO(self.raw), self.dest, self.digest)
        self.assertFalse(self.dest.exists())

    def test_wrong_filename(self):
        with self.assertRaisesRegex(ValueError, 'filename_required'):
            provision._publish(io.BytesIO(self.raw), self.root / 'other.pt', self.digest)

    def test_pinned_cli_rejects_untrusted_bytes(self):
        src = self.root / 'source.pt'
        src.write_bytes(self.raw)
        self.assertEqual(provision.main([str(self.dest), '--source', str(src)]), 2)
        self.assertFalse(self.dest.exists())
