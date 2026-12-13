import unittest
from pathlib import Path
from unittest.mock import patch
from Zoeanimation.job_control import JobControlSession
from Zoeanimation.playback_snapshot import prepare_playback
from Zoeanimation.tests import test_output_history as fixture


class PlaybackSnapshotTests(unittest.TestCase):
    setUp = fixture.OutputHistoryTests.setUp
    completed = fixture.OutputHistoryTests.completed
    start = fixture.OutputHistoryTests.start
    post = fixture.OutputHistoryTests.post

    def test_independent_read_only_copy_and_reuse(self):
        original = self.completed()
        result = prepare_playback(self.queue, 'first')
        path = Path(result['path'])
        self.assertNotEqual(path, original)
        self.assertEqual(path.stat().st_mode & 0o777, 0o400)
        self.assertEqual(result, prepare_playback(self.queue, 'first'))
        original.write_bytes(b'changed bytes')
        self.assertEqual(path.read_bytes(), b'fixture video')
        with self.assertRaises(ValueError):
            prepare_playback(self.queue, 'first')

    def test_tampered_cache_and_symlink_rejected(self):
        self.completed()
        path = Path(prepare_playback(self.queue, 'first')['path'])
        path.chmod(0o600)
        path.write_bytes(b'changed bytes')
        path.chmod(0o400)
        with self.assertRaises(ValueError):
            prepare_playback(self.queue, 'first')
        path.unlink()
        path.symlink_to(self.root/'first.mp4')
        with self.assertRaises(ValueError):
            prepare_playback(self.queue, 'first')

    def test_capacity_and_changed_source_fail_without_copy(self):
        original = self.completed()
        with patch('Zoeanimation.playback_snapshot.MAX_TOTAL_BYTES', 1):
            with self.assertRaises(ValueError):
                prepare_playback(self.queue, 'first')
        from Zoeanimation.output_history import retrieve_video
        receipt = retrieve_video(self.queue, 'first')
        original.write_bytes(b'changed bytes')
        with patch('Zoeanimation.playback_snapshot.retrieve_video', return_value=receipt):
            with self.assertRaises(ValueError):
                prepare_playback(self.queue, 'first')
        self.assertEqual(list(self.root.glob('.playback-*')), [])

    def test_authenticated_transport(self):
        self.completed()
        self.start(JobControlSession(self.queue))
        command = dict(action='prepare_playback', job_id='first')
        self.assertEqual(self.post(command, token='wrong')[0], 401)
        self.assertEqual(self.post(dict(command,path='/tmp/video.mp4'))[0], 400)
        status, body = self.post(command)
        self.assertEqual(status, 200)
        self.assertEqual(body['result']['scope'], 'verified_playback_snapshot')
        self.assertFalse(body['result']['continuous_integrity_verified'])
