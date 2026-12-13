import unittest
from contextlib import closing
from unittest.mock import patch

from Zoeanimation.media_retention import inspect_retention
from Zoeanimation.owned_queue import OwnedQueue
from Zoeanimation.tests import test_media_handover as fixture


class RetentionTests(unittest.TestCase):
    setUp = fixture.MediaHandoverTests.setUp
    snapshot = fixture.MediaHandoverTests.snapshot
    setup_profile = fixture.MediaHandoverTests.setup_profile
    approved = fixture.MediaHandoverTests.approved
    prepare = fixture.MediaHandoverTests.prepare

    def test_pending_then_durable_bound_record(self):
        owner, profile = self.approved()
        summary, submission = self.prepare(owner, profile)
        self.assertEqual(inspect_retention(owner)['items'][0]['status'], 'pending_review')
        owner.media.submit(summary['ticket'], summary['approval_sha256'], approved=True)
        restarted = OwnedQueue(self.root)
        report = inspect_retention(restarted)
        self.assertEqual(report['items'], [{'job_id':'media','status':'bound_media_present','safe_to_delete':False}])
        self.assertNotIn(summary['ticket'], repr(report))
        self.assertFalse(report['content_integrity_verified'])
        submission.request.reference_image.unlink()
        self.assertEqual(inspect_retention(restarted)['items'][0]['status'], 'bound_media_missing')

    def test_unsubmitted_restart_retains_unknown(self):
        owner, profile = self.approved()
        _, submission = self.prepare(owner, profile)
        report = inspect_retention(OwnedQueue(self.root))
        self.assertEqual(report['items'][0]['status'], 'unbound_requires_review')
        self.assertFalse(report['items'][0]['safe_to_delete'])
        self.assertTrue(submission.request.reference_image.exists())
        self.assertTrue(inspect_retention(owner, limit=1)['truncated'])

    def test_binding_failure_rolls_back_job_and_approval(self):
        owner, profile = self.approved()
        summary, _ = self.prepare(owner, profile)
        with patch('Zoeanimation.media_retention.store_binding', side_effect=ValueError('fixture')):
            with self.assertRaises(ValueError):
                owner.media.submit(summary['ticket'], summary['approval_sha256'], approved=True)
        with closing(owner.queue._connect()) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM jobs').fetchone()[0], 0)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM reviewed_submission').fetchone()[0], 0)
        self.assertEqual(len(owner.media.inspect()['reviews']), 1)

    def test_detail_requires_owner_and_exact_ticket(self):
        owner, profile = self.approved()
        summary, _ = self.prepare(owner, profile, prompt='private fixture instructions')
        self.assertNotIn('prompt', owner.media.inspect()['reviews'][0])
        command = {'action':'prepared_detail','ticket':summary['ticket']}
        with self.assertRaises(PermissionError):
            owner.session.request('wrong', command)
        detail = owner.session.request(owner.session.owner_credential(), command)
        self.assertEqual(detail['prompt'], 'private fixture instructions')
        self.assertEqual(detail['approval_sha256'], summary['approval_sha256'])
        self.assertNotIn(str(self.root), repr(detail))

    def test_corrupt_binding_rejected(self):
        owner, profile = self.approved()
        summary, _ = self.prepare(owner, profile)
        owner.media.submit(summary['ticket'], summary['approval_sha256'], approved=True)
        with closing(owner.queue._connect()) as db, db:
            db.execute("UPDATE reviewed_media_binding SET reference_name='/outside.png'")
        with self.assertRaises(ValueError):
            inspect_retention(owner)
