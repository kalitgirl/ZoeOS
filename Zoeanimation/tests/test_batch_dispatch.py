import unittest
from dataclasses import replace
from threading import Barrier, Event
from unittest.mock import patch

from Zoeanimation import job_journal
from Zoeanimation.batch_dispatch import BatchJob, dispatch_batch, inspect_execution, release_finished_batch
from Zoeanimation.multi_gpu import reserve_batch, release_batch
from Zoeanimation.tests import test_multi_gpu


class BatchDispatchTests(unittest.TestCase):
    setUp = test_multi_gpu.MultiGPUTests.setUp
    candidate = test_multi_gpu.MultiGPUTests.candidate

    def prepare(self):
        candidates = [self.candidate('gpu_a', 0), self.candidate('gpu_b', 1)]
        token = reserve_batch(self.queue, candidates, approved=True)
        jobs = [BatchJob(c, self.request, self.checkpoint, {}, self.review, Event()) for c in candidates]
        return token, jobs

    def test_concurrent_independent_cancel_and_terminal_release(self):
        token, jobs = self.prepare()
        barrier = Barrier(2)
        def execute(request, output, **kwargs):
            barrier.wait(timeout=5)
            self.assertEqual([j['state'] for j in inspect_execution(self.queue)], ['dispatching','dispatching'])
            with self.assertRaisesRegex(ValueError, 'terminal reconciliation'):
                release_batch(self.queue, token, approved=True)
            if output.stem == 'gpu_a':
                jobs[0].cancel.set()
            barrier.wait(timeout=5)
            return {'status':'cancelled' if kwargs['cancel'].is_set() else 'failed'}
        with patch.object(job_journal, 'run_isolated', side_effect=execute):
            result = dispatch_batch(self.queue, token, jobs, confirm_model_load=True)
        self.assertEqual([j['outcome'] for j in result['jobs']], ['cancelled','failed'])
        self.assertTrue(all(j['state']=='terminal' for j in result['jobs']))
        with self.assertRaises(ValueError):
            release_finished_batch(self.queue, token, approved=True)
        self.assertEqual(release_finished_batch(self.queue, token, approved=True, processes_stopped=True), 2)

    def test_exception_retains_reservation_and_sibling_finishes(self):
        token, jobs = self.prepare()
        def execute(request, output, **kwargs):
            if output.stem == 'gpu_a':
                raise RuntimeError('fixture failure')
            return {'status':'cancelled'}
        with patch.object(job_journal, 'run_isolated', side_effect=execute):
            result = dispatch_batch(self.queue, token, jobs, confirm_model_load=True)
        self.assertEqual([j['state'] for j in result['jobs']], ['uncertain','terminal'])
        with self.assertRaises(ValueError):
            release_finished_batch(self.queue, token, approved=True, processes_stopped=True)
        self.assertEqual(len(inspect_execution(self.queue)), 2)

    def test_changed_workload_blocks_entire_batch(self):
        token, jobs = self.prepare()
        jobs[0].request.reference_image.write_bytes(b'changed')
        with patch.object(job_journal, 'run_isolated') as run:
            with self.assertRaisesRegex(ValueError, 'changed'):
                dispatch_batch(self.queue, token, jobs, confirm_model_load=True)
            run.assert_not_called()
        self.assertEqual([j['state'] for j in inspect_execution(self.queue)], ['reserved','reserved'])

    def test_same_cancel_event_and_missing_consent(self):
        token, jobs = self.prepare()
        with self.assertRaises(ValueError):
            dispatch_batch(self.queue, token, jobs)
        with self.assertRaisesRegex(ValueError, 'Independent'):
            dispatch_batch(self.queue, token, [jobs[0], replace(jobs[1], cancel=jobs[0].cancel)], confirm_model_load=True)

    def test_dispatch_cannot_repeat(self):
        token, jobs = self.prepare()
        with patch.object(job_journal, 'run_isolated', return_value={'status':'cancelled'}) as run:
            dispatch_batch(self.queue, token, jobs, confirm_model_load=True)
            with self.assertRaisesRegex(ValueError, 'already dispatched'):
                dispatch_batch(self.queue, token, jobs, confirm_model_load=True)
            self.assertEqual(run.call_count, 2)
