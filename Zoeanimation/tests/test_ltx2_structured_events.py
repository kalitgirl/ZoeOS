import json
import unittest
from dataclasses import asdict
from datetime import datetime
from Zoeanimation.adapters.ltx2.jobs import JobController
from Zoeanimation.adapters.ltx2.request import AnimationRequest


class StructuredEventTests(unittest.TestCase):
    def test_progress_events(self):
        controller = JobController()
        job = controller.submit(AnimationRequest("Zoe waves"))
        controller.prepare(job.id)
        events = controller.drain_structured_events()
        self.assertEqual([e.sequence for e in events], [1, 2])
        self.assertEqual([e.planning_percent for e in events], [0, 100])
        for event in events:
            payload = json.loads(json.dumps(asdict(event)))
            self.assertEqual(payload["schema_version"], 1)
            self.assertEqual(payload["job_id"], job.id)
            self.assertIsNone(payload["rendering_percent"])
            self.assertIsNone(payload["eta_seconds"])
            self.assertIsNotNone(datetime.fromisoformat(payload["timestamp"]).tzinfo)
        self.assertEqual(controller.drain_events(), ())
