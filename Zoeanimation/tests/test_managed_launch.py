import unittest
from threading import Event
from time import monotonic, sleep
from unittest.mock import patch

from Zoeanimation import job_journal
from Zoeanimation.tests import test_launch_review as fixture


class ManagedLaunchTests(unittest.TestCase):
    setUp = fixture.LaunchReviewTests.setUp
    snapshot = fixture.LaunchReviewTests.snapshot
    setup_profile = fixture.LaunchReviewTests.setup_profile
    approved = fixture.LaunchReviewTests.approved
    prepare = fixture.LaunchReviewTests.prepare
    queued = fixture.LaunchReviewTests.queued
    diagnostic = fixture.LaunchReviewTests.diagnostic
    start = fixture.LaunchReviewTests.start
    post = fixture.LaunchReviewTests.post

    def wait_finished(self, owner):
        deadline = monotonic()+5
        while monotonic()<deadline:
            receipt = owner.managed.inspect()['receipt']
            if receipt and receipt['status']=='finished':
                return receipt
            sleep(.01)
        self.fail('No terminal receipt')

    def test_authenticated_start_cancel_and_replay(self):
        owner, summary, _ = self.queued()
        self.addCleanup(owner.managed.close)
        self.start(owner.session)
        started = Event()
        def execute(*args, **kwargs):
            started.set()
            self.assertTrue(kwargs['cancel'].wait(5))
            return {'status':'cancelled'}
        cmd = dict(action='start_generation',job_id='media',approval_sha256=summary['approval_sha256'],approved=True)
        with patch('Zoeanimation.launch_review.metadata.version',return_value='fixture'), patch('Zoeanimation.launch_review.inspect_device',return_value=self.diagnostic()), patch.object(job_journal,'run_isolated',side_effect=execute) as run:
            self.assertEqual(self.post(cmd)[0],400)
            self.assertEqual(self.post(dict(action='launch_preflight',job_id='media',approved=True))[0],200)
            self.assertEqual(self.post(cmd,token='wrong')[0],401)
            self.assertEqual(self.post(dict(cmd,approved=1))[0],400)
            code, body = self.post(cmd)
            self.assertEqual(code,200)
            receipt = body['result']
            self.assertEqual(receipt['status'],'accepted')
            self.assertTrue(started.wait(5))
            self.assertEqual(self.post(cmd)[0],400)
            cancel = dict(action='cancel_managed_launch',job_id='media',launch_id=receipt['launch_id'],approved=True)
            self.assertEqual(self.post(dict(cancel,launch_id='stale'))[0],400)
            self.assertTrue(self.post(cancel)[1]['result']['cancellation_requested'])
            self.assertEqual(self.wait_finished(owner)['outcome'],'cancelled')
            self.assertEqual(self.post(dict(action='managed_launch_status'))[1]['result']['receipt']['outcome'],'cancelled')
            self.assertEqual(self.post(cmd)[0],400)
            self.assertEqual(run.call_count,1)

    def test_close_cancels_and_refuses_new_work(self):
        owner, summary, _ = self.queued()
        entered = Event()
        def execute(*args, **kwargs):
            entered.set()
            self.assertTrue(kwargs['cancel'].wait(5))
            return {'status':'cancelled'}
        with patch('Zoeanimation.launch_review.metadata.version',return_value='fixture'), patch('Zoeanimation.launch_review.inspect_device',return_value=self.diagnostic()), patch.object(job_journal,'run_isolated',side_effect=execute):
            owner.managed.preflight('media',approved=True)
            owner.managed.start('media',summary['approval_sha256'],approved=True)
            self.assertTrue(entered.wait(5))
            self.assertTrue(owner.managed.close())
            self.assertEqual(self.wait_finished(owner)['outcome'],'cancelled')
            with self.assertRaises(ValueError):
                owner.managed.preflight('media',approved=True)

    def test_fresh_resource_failure_and_expiry(self):
        owner, summary, _ = self.queued()
        self.addCleanup(owner.managed.close)
        with patch('Zoeanimation.launch_review.metadata.version',return_value='fixture'), patch('Zoeanimation.launch_review.inspect_device',side_effect=[self.diagnostic(),self.diagnostic(),self.diagnostic(1)]), patch.object(job_journal,'run_isolated') as run:
            owner.managed.preflight('media',approved=True)
            with patch('Zoeanimation.managed_launch.monotonic',return_value=monotonic()+121):
                with self.assertRaises(ValueError):
                    owner.managed.start('media',summary['approval_sha256'],approved=True)
            owner.managed.preflight('media',approved=True)
            owner.managed.start('media',summary['approval_sha256'],approved=True)
            self.assertEqual(self.wait_finished(owner)['outcome'],'blocked')
            run.assert_not_called()

    def test_uncertain_shutdown_does_not_release(self):
        owner, summary, _ = self.queued()
        entered, release = Event(), Event()
        def execute(*args, **kwargs):
            entered.set()
            release.wait(5)
            raise RuntimeError('fixture')
        with patch('Zoeanimation.launch_review.metadata.version',return_value='fixture'), patch('Zoeanimation.launch_review.inspect_device',return_value=self.diagnostic()), patch.object(job_journal,'run_isolated',side_effect=execute):
            owner.managed.preflight('media',approved=True)
            owner.managed.start('media',summary['approval_sha256'],approved=True)
            try:
                self.assertTrue(entered.wait(5))
                self.assertFalse(owner.managed.close(timeout=.01))
                self.assertTrue(owner.managed.inspect()['receipt']['cancellation_requested'])
            finally:
                release.set()
                owner.managed.close()
            self.assertEqual(self.wait_finished(owner)['outcome'],'execution_uncertain')
            self.assertTrue(owner.queue.review_schedule([owner.media.launch_entry('media').submission.budget], self.diagnostic()['host'].inventory)['exclusive_slot_occupied'])
