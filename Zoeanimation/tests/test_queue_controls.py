import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

from Zoeanimation import job_journal
from Zoeanimation.multi_gpu import reserve_batch
from Zoeanimation.queue_controls import reprioritise
from Zoeanimation.tests import test_multi_gpu


class PriorityTests(unittest.TestCase):
    setUp = test_multi_gpu.MultiGPUTests.setUp
    candidate = test_multi_gpu.MultiGPUTests.candidate

    def edit(self, job_id, expected=0, new=5, approved=True):
        return reprioritise(self.queue, job_id, expected_priority=expected, new_priority=new, approved=approved)

    def test_priority_changes_order(self):
        self.assertTrue(self.edit('second')['state_modified'])
        self.assertEqual(self.queue.review_schedule([self.budget], self.inventory)['candidate_job_id'], 'second')
        with self.assertRaisesRegex(ValueError, 'priority changed'):
            self.edit('second')

    def test_requires_approval_and_valid_value(self):
        for kwargs in ({'approved': False}, {'new': True}, {'new': 101}):
            with self.assertRaises(ValueError):
                self.edit('first', **kwargs)

    def test_claimed_and_batch_jobs_rejected(self):
        token = self.queue.claim_next('first', [self.budget], self.inventory, approved=True)
        with self.assertRaisesRegex(ValueError, 'Reserved'):
            self.edit('first')
        self.queue.release_unstarted('first', token)
        candidate = self.candidate('gpu', 0)
        reserve_batch(self.queue, [candidate], approved=True)
        with self.assertRaisesRegex(ValueError, 'Reserved'):
            self.edit('gpu')

    def test_existing_journal_rejected(self):
        with patch.object(job_journal, 'run_isolated', return_value={'status':'cancelled'}):
            job_journal.run_recoverable(self.request, self.root / 'first.mp4', journal_root=self.root, job_id='first')
        with self.assertRaisesRegex(ValueError, 'journal'):
            self.edit('first')

    def test_competing_edits_one_winner(self):
        barrier = Barrier(2)
        def attempt(priority):
            barrier.wait(timeout=5)
            try:
                self.edit('first', new=priority)
                return True
            except ValueError:
                return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sum(pool.map(attempt, [5, 6])), 1)
