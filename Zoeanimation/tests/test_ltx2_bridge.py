import json
import unittest
from Zoeanimation.adapters.ltx2.bridge import PlanningBridge


class BridgeTests(unittest.TestCase):
    def test_lifecycle(self):
        bridge = PlanningBridge()
        def send(command, **kwargs):
            return json.loads(bridge.process_line(json.dumps(
                dict(version=1, command=command, **kwargs))))
        submitted = send("submit", request={"prompt": "Zoe waves"})
        self.assertTrue(submitted["ok"])
        job_id = submitted["job"]["id"]
        prepared = send("prepare", job_id=job_id)
        self.assertEqual(prepared["job"]["state"], "blocked")
        self.assertEqual(prepared["events"][0]["planning_percent"], 100)
        self.assertFalse(send("generate", job_id=job_id)["ok"])
        self.assertEqual(send("cancel", job_id=job_id)["job"]["state"], "cancelled")

    def test_invalid_commands(self):
        bridge = PlanningBridge()
        for line in ("not json", "[]", '{"version":2}', '{"version":1,"command":"get"}'):
            self.assertFalse(json.loads(bridge.process_line(line))["ok"])
