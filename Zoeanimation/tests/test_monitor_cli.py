import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from Zoeanimation import job_journal


@unittest.skipUnless(os.name == 'posix', 'POSIX journal required')
class MonitorCLITests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def invoke(self, job_id):
        return subprocess.run([sys.executable, '-m', 'Zoeanimation.monitor_cli',
                               '--journal-root', str(self.root), '--job-id', job_id],
                              capture_output=True, text=True, timeout=10)

    def test_missing_job_does_not_create_files(self):
        result = self.invoke('missing')
        self.assertEqual(result.returncode, 0)
        snapshot = json.loads(result.stdout)
        self.assertEqual(snapshot['schema_version'], 1)
        self.assertEqual(snapshot['job']['status'], 'not_started')
        self.assertEqual(list(self.root.iterdir()), [])

    def test_terminal_job_json(self):
        with patch.object(job_journal, 'run_isolated', return_value={'status': 'cancelled'}):
            job_journal.run_recoverable(None, self.root / 'result.mp4', journal_root=self.root, job_id='test')
        record = self.root / 'test' / 'record.json'
        before = record.read_bytes()
        result = self.invoke('test')
        self.assertEqual(result.returncode, 0)
        snapshot = json.loads(result.stdout)['job']
        self.assertEqual(snapshot['status'], 'cancelled')
        self.assertIsNone(snapshot['percent'])
        self.assertGreaterEqual(snapshot['total_elapsed_seconds'], 0)
        self.assertEqual(record.read_bytes(), before)

    def test_invalid_identifier_rejected(self):
        result = self.invoke('../outside')
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, '')
        self.assertEqual(list(self.root.iterdir()), [])
