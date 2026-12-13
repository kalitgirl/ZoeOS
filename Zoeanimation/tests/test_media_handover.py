from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from threading import Barrier
import unittest
from unittest.mock import patch

from Zoeanimation.generation_profiles import approve_profile, profile_digest
from Zoeanimation.media_handover import _copy_media
from Zoeanimation.owned_queue import OwnedQueue
from Zoeanimation.tests import test_generation_profiles as fixture, test_control_http
from Zoeanimation import job_journal


class MediaHandoverTests(unittest.TestCase):
    setUp = fixture.GenerationProfileTests.setUp
    snapshot = fixture.GenerationProfileTests.snapshot
    setup_profile = fixture.GenerationProfileTests.setup_profile
    start = test_control_http.ControlHTTPTests.start
    post = test_control_http.ControlHTTPTests.post

    def approved(self):
        _, profile = self.setup_profile()
        owner = OwnedQueue(self.root)
        approve_profile(owner, profile, expected_sha256=profile_digest(profile), approved=True)
        return owner, profile

    def prepare(self, owner, profile, **overrides):
        args = dict(job_id='media', output=self.output, reference_image=self.request.reference_image,
                    driving_video=self.request.driving_video, prompt='fixture', approved=True)
        args.update(overrides)
        return owner.media.prepare(profile, **args)

    def command(self, summary):
        return dict(action='submit_prepared', ticket=summary['ticket'], approval_sha256=summary['approval_sha256'], approved=True)

    def test_copy_and_authenticated_one_use_submission(self):
        owner, profile = self.approved()
        summary, submission = self.prepare(owner, profile)
        self.assertEqual(summary['reference_sha256'], hashlib.sha256(b'fixture image').hexdigest())
        self.assertEqual(submission.request.reference_image.stat().st_mode & 0o777, 0o400)
        self.request.reference_image.write_bytes(b'original changed')
        self.assertEqual(submission.request.reference_image.read_bytes(), b'fixture image')
        self.start(owner.session)
        code, response = self.post({'action':'prepared_media'})
        self.assertEqual(code, 200)
        self.assertEqual(response['result']['reviews'], [summary])
        self.assertNotIn(str(self.root), repr(response))
        command = self.command(summary)
        with patch.object(job_journal, 'run_isolated') as run:
            self.assertEqual(self.post(command, token='wrong')[0], 401)
            self.assertEqual(self.post(dict(command, approved=1))[0], 400)
            self.assertEqual(self.post(dict(command, approval_sha256='0'*64))[0], 400)
            self.assertEqual(self.post(command)[1]['result']['status'], 'queued')
            self.assertEqual(self.post(command)[0], 400)
            run.assert_not_called()
        self.assertTrue(submission.request.reference_image.is_file())
        self.assertEqual(owner.media.inspect()['reviews'], [])

    def test_modified_staged_media_rejected(self):
        owner, profile = self.approved()
        summary, submission = self.prepare(owner, profile)
        path = submission.request.reference_image
        path.chmod(0o600)
        path.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'changed'):
            owner.media.submit(summary['ticket'], summary['approval_sha256'], approved=True)
        self.assertEqual(owner.session.request(owner.session.owner_credential(), {'action':'queue'})['jobs'], [])

    def test_consent_symlink_fifo_and_size(self):
        owner, profile = self.approved()
        with self.assertRaises(ValueError):
            self.prepare(owner, profile, approved=False)
        link = self.root / 'link.png'
        link.symlink_to(self.request.reference_image)
        with self.assertRaises(OSError):
            self.prepare(owner, profile, reference_image=link)
        fifo = self.root / 'fifo.png'
        os.mkfifo(fifo)
        with self.assertRaises(ValueError):
            self.prepare(owner, profile, reference_image=fifo)
        with self.assertRaises(ValueError):
            _copy_media(self.request.reference_image, self.root / 'small.png', 2)
        self.assertEqual(list(self.root.glob('.reviewed-media-*')), [])

    def test_racing_ticket_consumption_one_winner(self):
        owner, profile = self.approved()
        summary, _ = self.prepare(owner, profile)
        barrier = Barrier(2)
        def submit(_):
            barrier.wait(timeout=5)
            try:
                owner.media.submit(summary['ticket'], summary['approval_sha256'], approved=True)
                return True
            except ValueError:
                return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sum(pool.map(submit, range(2))), 1)

    def test_restart_does_not_replay_unsubmitted_ticket(self):
        owner, profile = self.approved()
        summary, _ = self.prepare(owner, profile)
        restarted = OwnedQueue(self.root)
        self.assertEqual(restarted.media.inspect()['reviews'], [])
        with self.assertRaises(ValueError):
            restarted.media.submit(summary['ticket'], summary['approval_sha256'], approved=True)
