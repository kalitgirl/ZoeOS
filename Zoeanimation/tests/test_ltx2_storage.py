import tempfile
import unittest
from pathlib import Path

from Zoeanimation.adapters.ltx2.jobs import JobController
from Zoeanimation.adapters.ltx2.request import AnimationRequest
from Zoeanimation.adapters.ltx2.storage import JobStore


class StorageTests(unittest.TestCase):
    def test_recovery(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "jobs.sqlite"
            store = JobStore(path)
            controller = JobController()
            queued = controller.submit(AnimationRequest("Zoe waves"))
            store.save(queued)
            blocked = controller.prepare(controller.submit(AnimationRequest("Zoe walks")).id)
            store.save(blocked)
            cancelled = controller.cancel(controller.submit(AnimationRequest("Zoe sits")).id)
            store.save(cancelled)
            failed = controller.prepare(controller.submit(AnimationRequest("Zoe dances")).id, max_output_bytes=1)
            store.save(failed)
            restored_controller = JobController()
            recovered = JobStore(path).recover(restored_controller)
            self.assertEqual(recovered, JobStore(path).recover(restored_controller))
            self.assertEqual({job.request.prompt for job in recovered}, {"Zoe waves", "Zoe walks"})
            self.assertTrue(all(job.state == "queued" and job.render_plan is None for job in recovered))
            self.assertEqual({queued.id, blocked.id}, {job.id for job in recovered})

    def test_save_updates_state(self):
        with tempfile.TemporaryDirectory() as directory:
            store = JobStore(Path(directory) / "jobs.sqlite")
            controller = JobController()
            job = controller.submit(AnimationRequest("Zoe waves"))
            store.save(job)
            store.save(controller.cancel(job.id))
            self.assertEqual(store.recover(JobController()), ())
