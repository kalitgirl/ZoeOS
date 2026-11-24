import tempfile
import unittest
from pathlib import Path
from Zoeanimation.adapters.ltx2.jobs import JobController
from Zoeanimation.adapters.ltx2.request import AnimationRequest
from Zoeanimation.adapters.ltx2.storage import JobStore


class EventTests(unittest.TestCase):
    def test_persistent_transitions(self):
        with tempfile.TemporaryDirectory() as directory:
            store = JobStore(Path(directory) / "jobs.sqlite")
            controller = JobController(save=store.save)
            job = controller.submit(AnimationRequest("Zoe waves"))
            controller.prepare(job.id)
            controller.cancel(job.id)
            self.assertEqual(controller.drain_events(), (
                (job.id, "queued"), (job.id, "blocked"), (job.id, "cancelled")))
            self.assertEqual(controller.drain_events(), ())
            self.assertEqual(store.recover(JobController()), ())

    def test_failed_write_does_not_publish_transition(self):
        def save(job):
            if job.state != "queued":
                raise OSError("storage unavailable")
        controller = JobController(save=save)
        job = controller.submit(AnimationRequest("Zoe waves"))
        controller.drain_events()
        with self.assertRaises(OSError):
            controller.cancel(job.id)
        self.assertEqual(controller.get(job.id).state, "queued")
        self.assertEqual(controller.drain_events(), ())
