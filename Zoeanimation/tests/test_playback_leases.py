import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from Zoeanimation.generation_queue import GenerationQueue
from Zoeanimation.job_control import JobControlSession
from Zoeanimation.output_management import inspect_cache, remove_cache_copy
from Zoeanimation.playback_leases import release_playback
from Zoeanimation.playback_snapshot import prepare_playback
from Zoeanimation.tests import test_output_history as fixture


class PlaybackLeaseTests(unittest.TestCase):
    setUp = fixture.OutputHistoryTests.setUp
    completed = fixture.OutputHistoryTests.completed
    start = fixture.OutputHistoryTests.start
    post = fixture.OutputHistoryTests.post

    def test_multiple_leases_survive_restart_and_block_cleanup(self):
        original = self.completed()
        a = prepare_playback(self.queue, 'first', lease=True)
        b = prepare_playback(self.queue, 'first', lease=True)
        self.assertNotEqual(a['lease_id'], b['lease_id'])
        self.assertEqual(a['path'], b['path'])
        restarted = GenerationQueue(self.root)
        self.assertEqual(inspect_cache(restarted)['active_leases'], 2)
        def remove():
            return remove_cache_copy(restarted, a['artifact_sha256'], 'mp4', approved=True, playback_stopped=True)
        with self.assertRaisesRegex(ValueError, 'active leases'):
            remove()
        self.assertTrue(release_playback(restarted, a['lease_id'], approved=True)['released'])
        with self.assertRaisesRegex(ValueError, 'active leases'):
            remove()
        self.assertTrue(release_playback(restarted, b['lease_id'], approved=True)['released'])
        self.assertFalse(release_playback(restarted, b['lease_id'], approved=True)['released'])
        remove()
        self.assertFalse(Path(a['path']).exists())
        self.assertEqual(original.read_bytes(), b'fixture video')

    def test_concurrent_acquisition_and_capacity(self):
        self.completed()
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: prepare_playback(self.queue, 'first', lease=True), range(4)))
        self.assertEqual(len({r['lease_id'] for r in results}), 4)
        self.assertEqual(inspect_cache(self.queue)['entries'][0]['lease_count'], 4)
        with patch('Zoeanimation.playback_leases.MAX_LEASES', 4):
            with self.assertRaises(ValueError):
                prepare_playback(self.queue, 'first', lease=True)
        self.assertEqual(inspect_cache(self.queue)['active_leases'], 4)

    def test_authenticated_release_and_no_token_leak(self):
        self.completed()
        self.start(JobControlSession(self.queue))
        code, body = self.post(dict(action='acquire_playback', job_id='first'))
        self.assertEqual(code, 200)
        token = body['result']['lease_id']
        self.assertNotIn(token, repr(self.post(dict(action='playback_cache'))))
        command = dict(action='release_playback', lease_id=token, approved=True)
        self.assertEqual(self.post(command, token='wrong')[0], 401)
        self.assertEqual(self.post(dict(command, approved=1))[0], 400)
        self.assertEqual(inspect_cache(self.queue)['active_leases'], 1)
        self.assertTrue(self.post(command)[1]['result']['released'])
        self.assertEqual(inspect_cache(self.queue)['active_leases'], 0)
