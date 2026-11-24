import unittest
from Zoeanimation.adapters.ltx2.jobs import JobController
from Zoeanimation.adapters.ltx2.request import AnimationRequest


class JobTests(unittest.TestCase):
    def setUp(self):
        self.controller = JobController()
        self.job = self.controller.submit(AnimationRequest("Zoe waves"))

    def test_prepare_never_runs_model(self):
        result = self.controller.prepare(self.job.id)
        self.assertEqual(result.state, "blocked")
        self.assertFalse(result.render_plan.execution_ready)

    def test_cancel_is_idempotent(self):
        result = self.controller.cancel(self.job.id)
        self.assertEqual(result.state, "cancelled")
        self.assertEqual(self.controller.cancel(self.job.id), result)
        with self.assertRaises(ValueError):
            self.controller.prepare(self.job.id)

    def test_retry_preserves_request(self):
        failed = self.controller.prepare(self.job.id, max_output_bytes=1)
        self.assertEqual(failed.state, "failed")
        retry = self.controller.retry(self.job.id)
        self.assertNotEqual(retry.id, self.job.id)
        self.assertEqual(retry.request, self.job.request)
        self.assertEqual(retry.state, "queued")

    def test_blocked_job_cannot_be_reprepared(self):
        self.controller.prepare(self.job.id)
        with self.assertRaises(ValueError):
            self.controller.prepare(self.job.id)
        self.assertEqual(self.controller.cancel(self.job.id).state, "cancelled")
