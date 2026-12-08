import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from Zoeanimation.generation_queue import GenerationQueue
from Zoeanimation.output_management import inspect_cache
from Zoeanimation.playback_leases import inspect_lease_recovery, recover_abandoned_leases
from Zoeanimation.playback_snapshot import prepare_playback
from Zoeanimation.tests import test_output_history as fixture


class ExportRecoveryTests(unittest.TestCase):
    setUp = fixture.OutputHistoryTests.setUp
    completed = fixture.OutputHistoryTests.completed

    def test_cli_exact_digest_and_no_overwrite(self):
        source = self.completed()
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        with tempfile.TemporaryDirectory() as work:
            destination = Path(work).resolve() / 'chosen video.mp4'
            base = [sys.executable, '-m', 'Zoeanimation.export_cli', '--journal-root', str(self.root),
                    '--job-id', 'first', '--destination', str(destination)]
            def run(d, approved=True):
                return subprocess.run(base+['--expected-sha256',d]+(['--approved'] if approved else []),
                                      capture_output=True, text=True, timeout=15)
            self.assertEqual(run(digest,False).returncode,2)
            self.assertEqual(run('0'*64).returncode,2)
            self.assertFalse(destination.exists())
            result = run(digest)
            self.assertEqual(result.returncode,0,result.stderr)
            receipt = json.loads(result.stdout)
            self.assertEqual(receipt['artifact_sha256'],digest)
            self.assertEqual(destination.read_bytes(),source.read_bytes())
            self.assertEqual(run(digest).returncode,2)
            self.assertEqual(destination.read_bytes(),b'fixture video')

    def test_recovery_requires_confirmation_and_preserves_files(self):
        original = self.completed()
        a = prepare_playback(self.queue,'first',lease=True)
        restarted = GenerationQueue(self.root)
        report = inspect_lease_recovery(restarted)
        self.assertEqual(report['count'],1)
        self.assertNotIn(a['lease_id'],repr(report))
        self.assertFalse(report['viewers_stopped_verified'])
        with self.assertRaises(ValueError):
            recover_abandoned_leases(restarted,report['snapshot_sha256'],approved=True)
        result = recover_abandoned_leases(restarted,report['snapshot_sha256'],approved=True,all_viewers_stopped=True)
        self.assertEqual(result['released_count'],1)
        self.assertEqual(inspect_cache(restarted)['active_leases'],0)
        self.assertTrue(Path(a['path']).exists())
        self.assertTrue(original.exists())

    def test_recovery_rejects_new_leases_and_replay(self):
        self.completed()
        prepare_playback(self.queue,'first',lease=True)
        stale = inspect_lease_recovery(self.queue)['snapshot_sha256']
        prepare_playback(self.queue,'first',lease=True)
        with self.assertRaisesRegex(ValueError,'changed'):
            recover_abandoned_leases(self.queue,stale,approved=True,all_viewers_stopped=True)
        self.assertEqual(inspect_cache(self.queue)['active_leases'],2)
        fresh = inspect_lease_recovery(self.queue)['snapshot_sha256']
        recover_abandoned_leases(self.queue,fresh,approved=True,all_viewers_stopped=True)
        with self.assertRaisesRegex(ValueError,'changed'):
            recover_abandoned_leases(self.queue,fresh,approved=True,all_viewers_stopped=True)
