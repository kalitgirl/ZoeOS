import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from Zoeanimation.owned_queue import OwnedQueue
from Zoeanimation.tests import test_generation_claim
from Zoeanimation import job_journal


class OwnedQueueTests(unittest.TestCase):
    setUp = test_generation_claim.QueueClaimTests.setUp
    claim = test_generation_claim.QueueClaimTests.claim
    dispatch = test_generation_claim.QueueClaimTests.dispatch

    def test_attach_only_once_and_loopback(self):
        owner = OwnedQueue(self.root)
        with self.assertRaises(ValueError):
            owner.attach(SimpleNamespace(server_address=('0.0.0.0', 123)))
        server = SimpleNamespace(server_address=('127.0.0.1', 123))
        owner.attach(server)
        self.assertIs(server.animation_job_control, owner.session)
        with self.assertRaises(ValueError):
            owner.attach(server)

    def test_queue_snapshot_and_priority(self):
        owner = OwnedQueue(self.root)
        session = owner.session
        key = session.owner_credential()
        result = session.request(key, {'action':'queue'})
        self.assertEqual(result['scope'], 'owned_queue_monitor')
        self.assertEqual(result['jobs'][0]['priority'], 0)
        self.assertNotIn(key, repr(result))
        session.request(key, dict(action='priority',job_id='second',expected_priority=0,new_priority=9,approved=True))
        result = session.request(key, {'action':'queue'})
        self.assertEqual(result['jobs'][0]['job_id'], 'second')
        self.assertEqual(result['jobs'][0]['priority'], 9)
        self.assertIsNone(result['jobs'][0]['attempt_id'])

    def test_owned_dispatch_registers_only_correct_attempt(self):
        owner = OwnedQueue(self.root)
        self.queue = owner.queue
        token = self.claim()
        session = owner.session
        key = session.owner_credential()
        def run(*args, **kwargs):
            jobs = session.request(key, {'action':'queue'})['jobs']
            first = next(j for j in jobs if j['job_id']=='first')
            second = next(j for j in jobs if j['job_id']=='second')
            self.assertIsNone(second['attempt_id'])
            session.request(key, dict(action='cancel',job_id='first',attempt_id=first['attempt_id'],approved=True))
            self.assertTrue(kwargs['cancel'].is_set())
            self.assertTrue(session.request(key, {'action':'queue'})['jobs'][0]['cancellation_requested'])
            return {'status':'cancelled'}
        with patch.object(job_journal, 'run_isolated', side_effect=run):
            result = self.dispatch(token, control_session=session)
        self.assertEqual(result['status'], 'cancelled')
        first = session.request(key, {'action':'queue'})['jobs'][0]
        self.assertEqual(first['status'], 'cancelled')
        self.assertIsNone(first['attempt_id'])

    def test_missing_root_not_created(self):
        path = self.root / 'missing'
        with self.assertRaises(OSError):
            OwnedQueue(path)
        self.assertFalse(path.exists())
