import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from Zoeanimation.profile_resolver import resolve_profile
from Zoeanimation.generation_profiles import profile_digest
from Zoeanimation.owned_queue import OwnedQueue
from Zoeanimation.tests import test_media_handover as fixture
from Zoeanimation import job_journal


class NativeHandoverTests(unittest.TestCase):
    setUp = fixture.MediaHandoverTests.setUp
    snapshot = fixture.MediaHandoverTests.snapshot
    setup_profile = fixture.MediaHandoverTests.setup_profile
    approved = fixture.MediaHandoverTests.approved
    start = fixture.MediaHandoverTests.start
    post = fixture.MediaHandoverTests.post

    def begin(self, owner, profile):
        return owner.native_handover.begin(profile.profile_id, profile_digest(profile), 'png', 'mp4', approved=True)

    def test_reconstruction_and_corruption(self):
        owner, profile = self.approved()
        restarted = OwnedQueue(self.root)
        digest = profile_digest(profile)
        self.assertEqual(profile_digest(resolve_profile(restarted.queue, profile.profile_id, digest)), digest)
        with closing(owner.queue._connect()) as db, db:
            db.execute("UPDATE approved_profile_recipe SET recipe='{}'")
        with self.assertRaises((ValueError, KeyError)):
            resolve_profile(owner.queue, profile.profile_id, digest)

    def test_http_grant_review_and_queue(self):
        owner, profile = self.approved()
        self.start(owner.session)
        command = dict(action='begin_native_media', profile_id=profile.profile_id, approval_sha256=profile_digest(profile), image_extension='png', video_extension='mp4', approved=True)
        self.assertEqual(self.post(command, token='wrong')[0], 401)
        self.assertEqual(self.post(dict(command, image_extension='../png'))[0], 400)
        status, body = self.post(command)
        self.assertEqual(status, 200)
        grant = body['result']
        folder = Path(grant['directory'])
        self.assertEqual(folder.stat().st_mode & 0o777, 0o700)
        (folder/grant['reference_name']).write_bytes(b'image')
        (folder/grant['driving_name']).write_bytes(b'video')
        finish = dict(action='finish_native_media', grant=grant['grant'], prompt='animate', approved=True)
        with patch.object(job_journal, 'run_isolated') as run:
            status, body = self.post(finish)
            self.assertEqual(status, 200)
            review = body['result']
            self.assertEqual(self.post(finish)[0], 400)
            self.assertEqual(self.post(dict(action='submit_prepared', ticket=review['ticket'], approval_sha256=review['approval_sha256'], approved=True))[1]['result']['status'], 'queued')
            run.assert_not_called()

    def test_symlink_and_restart_refused(self):
        owner, profile = self.approved()
        grant = self.begin(owner, profile)
        folder = Path(grant['directory'])
        (folder/grant['reference_name']).symlink_to(self.request.reference_image)
        (folder/grant['driving_name']).write_bytes(b'video')
        with self.assertRaises(OSError):
            owner.native_handover.finish(grant['grant'], 'animate', approved=True)
        with self.assertRaises(ValueError):
            OwnedQueue(self.root).native_handover.finish(grant['grant'], 'animate', approved=True)
        self.assertEqual(owner.media.inspect()['reviews'], [])
