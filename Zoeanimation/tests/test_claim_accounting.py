"""Durable budget accounting and explicit terminal claim reconciliation."""
import unittest
from dataclasses import replace
from unittest.mock import patch

from Zoeanimation import job_journal
from Zoeanimation.generation_queue import GenerationQueue
from Zoeanimation.tests import test_generation_claim


class ClaimAccountingTests(unittest.TestCase):
    setUp = test_generation_claim.QueueClaimTests.setUp
    claim = test_generation_claim.QueueClaimTests.claim
    dispatch = test_generation_claim.QueueClaimTests.dispatch
    def test_budget_persists_without_exposing_token(self):
        token = self.claim()
        self.queue = GenerationQueue(self.root)
        report = self.queue.inspect_claim()
        self.assertEqual(report['status'], 'unstarted_claim')
        self.assertEqual(report['budget']['ram_bytes'], 100)
        self.assertEqual(report['budget']['storage_bytes'], 20)
        self.assertFalse(report['physical_resources_reserved'])
        self.assertNotIn(token, repr(report))
        self.assertTrue(self.queue.release_unstarted('first', token))
        self.assertEqual(self.queue.inspect_claim()['status'], 'idle')

    def test_different_budget_does_not_dispatch(self):
        token = self.claim()
        with patch.object(job_journal, 'run_recoverable') as run:
            with self.assertRaisesRegex(ValueError, 'budget changed'):
                self.dispatch(token, budget=replace(self.budget, ram_bytes=150))
            run.assert_not_called()
        self.assertEqual(self.queue.inspect_claim()['status'], 'unstarted_claim')

    def test_terminal_reconciliation_requires_approval(self):
        token = self.claim()
        with patch.object(job_journal, 'run_isolated', return_value={'status': 'cancelled'}), patch.object(self.queue, 'release_finished', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.dispatch(token)
        self.queue = GenerationQueue(self.root)
        self.assertEqual(self.queue.inspect_claim()['status'], 'terminal_awaiting_shutdown_confirmation')
        with self.assertRaises(ValueError):
            self.queue.reconcile_claim('first', token, approved=True)
        self.assertFalse(self.queue.reconcile_claim('first', 'wrong', approved=True, processes_stopped=True))
        self.assertTrue(self.queue.reconcile_claim('first', token, approved=True, processes_stopped=True))
        self.assertEqual(self.queue.inspect_claim()['status'], 'idle')
        self.assertIsNotNone(self.claim('second'))

    def test_interrupted_claim_remains_held(self):
        token = self.claim()
        with patch.object(job_journal, 'run_isolated', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.dispatch(token)
        self.assertEqual(self.queue.inspect_claim()['status'], 'interrupted_or_uncertain_dispatch')
        with self.assertRaises(ValueError):
            self.queue.reconcile_claim('first', token, approved=True, processes_stopped=True)
        self.assertIsNone(self.claim('second'))

    def test_legacy_reservation_missing(self):
        token = self.claim()
        from contextlib import closing
        with closing(self.queue._connect()) as db, db:
            db.execute('DELETE FROM generation_reservation')
        self.assertEqual(self.queue.inspect_claim()['status'], 'legacy_claim_needs_review')
        with self.assertRaisesRegex(ValueError, 'budget changed'):
            self.dispatch(token)
        self.assertTrue(self.queue.release_unstarted('first', token))
