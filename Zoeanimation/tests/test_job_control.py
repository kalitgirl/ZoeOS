import unittest
from threading import Barrier, Event
from unittest.mock import patch

from Zoeanimation import job_journal
from Zoeanimation.batch_dispatch import dispatch_batch
from Zoeanimation.job_control import JobControlSession
from Zoeanimation.tests import test_batch_dispatch, test_generation_claim


class OwnerControlTests(unittest.TestCase):
    setUp = test_generation_claim.QueueClaimTests.setUp
    claim = test_generation_claim.QueueClaimTests.claim
    dispatch = test_generation_claim.QueueClaimTests.dispatch

    def control(self):
        session = JobControlSession(self.queue)
        return session, session.owner_credential()

    def test_authentication_and_priority(self):
        session, key = self.control()
        command = {'action':'priority','job_id':'second','expected_priority':0,'new_priority':5,'approved':True}
        for wrong in (None, 'x'*64, '£'*64):
            with self.assertRaises(PermissionError):
                session.request(wrong, command)
        self.assertTrue(session.request(key, command)['state_modified'])
        self.assertEqual(self.queue.review_schedule([self.budget], self.inventory)['candidate_job_id'], 'second')
        with self.assertRaises(ValueError):
            session.request(key, dict(command, new_priority=6))

    def test_strict_and_stale_attempt(self):
        session, key = self.control()
        with session.running(self.queue, 'first') as event:
            active = session.request(key, {'action':'inspect'})['jobs'][0]
            command = dict(action='cancel', job_id='first', attempt_id=active['attempt_id'], approved=True)
            for invalid in (dict(command, approved=1), dict(command, attempt_id='stale'), dict(command, pid=1)):
                with self.assertRaises(ValueError):
                    session.request(key, invalid)
            self.assertFalse(event.is_set())
        with session.running(self.queue, 'first') as event:
            with self.assertRaises(ValueError):
                session.request(key, command)
            self.assertFalse(event.is_set())
        self.assertEqual(session.request(key, {'action':'inspect'})['jobs'], [])

    def test_single_dispatch_registers_owned_event(self):
        session, key = self.control()
        token = self.claim()
        def run(*args, **kwargs):
            active = session.request(key, {'action':'inspect'})['jobs'][0]
            result = session.request(key, dict(action='cancel',job_id='first',attempt_id=active['attempt_id'],approved=True))
            self.assertTrue(kwargs['cancel'].is_set())
            self.assertFalse(result['shutdown_confirmed'])
            self.assertNotIn(key, repr(active))
            return {'status':'cancelled'}
        with patch.object(job_journal, 'run_isolated', side_effect=run):
            self.assertEqual(self.dispatch(token, control_session=session)['status'], 'cancelled')
        self.assertEqual(session.request(key, {'action':'inspect'})['jobs'], [])

    def test_failure_unregisters_but_retains_claim(self):
        session, key = self.control()
        token = self.claim()
        with patch.object(job_journal, 'run_isolated', side_effect=RuntimeError('fixture')):
            with self.assertRaises(RuntimeError):
                self.dispatch(token, control_session=session)
        self.assertEqual(session.request(key, {'action':'inspect'})['jobs'], [])
        self.assertIsNone(self.claim('second'))

    def test_shared_event_rejected(self):
        session, key = self.control()
        event = Event()
        with session.running(self.queue, 'first', event):
            with self.assertRaises(ValueError):
                with session.running(self.queue, 'second', event):
                    pass


class BatchControlTests(unittest.TestCase):
    setUp = test_batch_dispatch.BatchDispatchTests.setUp
    candidate = test_batch_dispatch.BatchDispatchTests.candidate
    prepare = test_batch_dispatch.BatchDispatchTests.prepare

    def test_owner_cancellation_is_per_job(self):
        session = JobControlSession(self.queue)
        key = session.owner_credential()
        token, jobs = self.prepare()
        barrier = Barrier(2)
        def run(request, output, **kwargs):
            barrier.wait(timeout=5)
            if output.stem == 'gpu_a':
                active = session.request(key, {'action':'inspect'})['jobs']
                self.assertEqual(len(active), 2)
                target = next(j for j in active if j['job_id']=='gpu_a')
                session.request(key, dict(action='cancel',job_id='gpu_a',attempt_id=target['attempt_id'],approved=True))
            barrier.wait(timeout=5)
            return {'status':'cancelled' if kwargs['cancel'].is_set() else 'failed'}
        with patch.object(job_journal, 'run_isolated', side_effect=run):
            result = dispatch_batch(self.queue, token, jobs, confirm_model_load=True, control_session=session)
        self.assertEqual([j['outcome'] for j in result['jobs']], ['cancelled','failed'])
        self.assertEqual(session.request(key, {'action':'inspect'})['jobs'], [])
