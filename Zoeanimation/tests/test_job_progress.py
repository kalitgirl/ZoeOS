import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from Zoeanimation import job_journal as journal
from Zoeanimation.job_progress import ProgressWriter, inspect_progress, read_stage


@unittest.skipUnless(os.name == 'posix', 'POSIX journal required')
class ProgressTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.work = self.root / '.zoe-animation-fixture'
        self.work.mkdir(mode=0o700)
        self.output = self.root / 'result.mp4'

    def test_order_and_no_estimated_percent(self):
        writer = ProgressWriter(self.work)
        writer.mark('worker_setup')
        writer.mark('model_loading')
        first = read_stage(self.work)
        writer.mark('inference')
        second = read_stage(self.work)
        self.assertEqual(second['stage'], 'inference')
        self.assertGreaterEqual(second['elapsed_seconds_at_stage'], first['elapsed_seconds_at_stage'])
        with self.assertRaises(ValueError):
            writer.mark('model_loading')

    def test_active_journal_and_terminal_duration(self):
        def run(*args, _journal_event, **kwargs):
            _journal_event('staging', self.work, None)
            ProgressWriter(self.work).mark('inference')
            report = inspect_progress(self.root, 'test')
            self.assertEqual(report['status'], 'active')
            self.assertEqual(report['stage'], 'inference')
            self.assertIsNone(report['percent'])
            return {'status': 'cancelled'}
        with patch.object(journal, 'run_isolated', side_effect=run):
            journal.run_recoverable(None, self.output, journal_root=self.root, job_id='test')
        report = inspect_progress(self.root, 'test')
        self.assertEqual(report['status'], 'cancelled')
        self.assertIsNone(report['stage'])
        self.assertGreaterEqual(report['total_elapsed_seconds'], 0)

    def test_invalid_and_linked_snapshots(self):
        p = self.work / 'progress.json'
        p.write_text(json.dumps({'schema_version':1,'sequence':True,'stage':'model_loading','elapsed_ns':5}))
        self.assertIsNone(read_stage(self.work))
        p.unlink()
        p.symlink_to(self.output)
        self.assertIsNone(read_stage(self.work))
        p.unlink()
        os.mkfifo(p)
        self.assertIsNone(read_stage(self.work))

    def test_not_started(self):
        self.assertEqual(inspect_progress(self.root, 'missing')['status'], 'not_started')
