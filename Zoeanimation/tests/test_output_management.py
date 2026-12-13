import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from Zoeanimation.job_control import JobControlSession
from Zoeanimation.output_management import export_video, inspect_cache, remove_cache_copy
from Zoeanimation.output_history import retrieve_video
from Zoeanimation.playback_snapshot import prepare_playback
from Zoeanimation.tests import test_output_history as fixture


class OutputManagementTests(unittest.TestCase):
    setUp = fixture.OutputHistoryTests.setUp
    completed = fixture.OutputHistoryTests.completed
    start = fixture.OutputHistoryTests.start
    post = fixture.OutputHistoryTests.post

    def destination(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        return Path(temp.name).resolve() / 'export.mp4'

    def test_export_exact_bytes_no_overwrite(self):
        source = self.completed()
        destination = self.destination()
        with self.assertRaises(ValueError):
            export_video(self.queue, 'first', destination)
        receipt = export_video(self.queue, 'first', destination, approved=True)
        self.assertEqual(destination.read_bytes(), source.read_bytes())
        self.assertEqual(receipt['artifact_sha256'], hashlib.sha256(destination.read_bytes()).hexdigest())
        with self.assertRaises(ValueError):
            export_video(self.queue, 'first', destination, approved=True)
        self.assertEqual(source.read_bytes(), b'fixture video')

    def test_changed_source_and_destinations_rejected(self):
        source = self.completed()
        destination = self.destination()
        for path in (self.root / 'other.mp4', destination.with_suffix('.webm')):
            with self.assertRaises(ValueError):
                export_video(self.queue, 'first', path, approved=True)
        receipt = retrieve_video(self.queue, 'first')
        source.write_bytes(b'changed bytes')
        with patch('Zoeanimation.output_management.retrieve_video', return_value=receipt):
            with self.assertRaises(ValueError):
                export_video(self.queue, 'first', destination, approved=True)
        self.assertFalse(destination.exists())
        self.assertEqual(list(destination.parent.iterdir()), [])

    def test_publication_race_does_not_clobber(self):
        self.completed()
        destination = self.destination()
        import os
        link = os.link
        def race(source, target, **kwargs):
            destination.write_bytes(b'existing')
            link(source, target, **kwargs)
        with patch('Zoeanimation.output_management.os.link', side_effect=race):
            with self.assertRaises(FileExistsError):
                export_video(self.queue, 'first', destination, approved=True)
        self.assertEqual(destination.read_bytes(), b'existing')

    def test_cache_cleanup_requires_confirmation_and_preserves_source(self):
        source = self.completed()
        copy = prepare_playback(self.queue, 'first')
        digest = copy['artifact_sha256']
        report = inspect_cache(self.queue)
        self.assertEqual(report['count'], 1)
        self.assertFalse(report['entries'][0]['safe_to_delete'])
        with self.assertRaises(ValueError):
            remove_cache_copy(self.queue, digest, 'mp4', approved=True)
        result = remove_cache_copy(self.queue, digest, 'mp4', approved=True, playback_stopped=True)
        self.assertEqual(result['removed_bytes'], len(b'fixture video'))
        self.assertFalse(Path(copy['path']).exists())
        self.assertEqual(source.read_bytes(), b'fixture video')
        self.assertEqual(inspect_cache(self.queue)['count'], 0)

    def test_tampered_copy_retained(self):
        self.completed()
        copy = prepare_playback(self.queue, 'first')
        path = Path(copy['path'])
        path.chmod(0o600)
        path.write_bytes(b'changed bytes')
        path.chmod(0o400)
        with self.assertRaises(ValueError):
            remove_cache_copy(self.queue, copy['artifact_sha256'], 'mp4', approved=True, playback_stopped=True)
        self.assertTrue(path.exists())

    def test_http_inspection_only(self):
        self.completed()
        prepare_playback(self.queue, 'first')
        self.start(JobControlSession(self.queue))
        self.assertEqual(self.post({'action':'playback_cache'},token='wrong')[0],401)
        code, body = self.post({'action':'playback_cache'})
        self.assertEqual(code,200)
        self.assertEqual(body['result']['count'],1)
        self.assertEqual(self.post({'action':'remove_cache_copy','approved':True})[0],400)
        self.assertEqual(self.post({'action':'export_video','job_id':'first','path':'/tmp/export.mp4'})[0],400)
