"""Local stdin/stdout planning bridge. No network or model execution."""
import json
import sys
from dataclasses import asdict
from .jobs import JobController
from .request import AnimationRequest


class PlanningBridge:
    def __init__(self, controller=None):
        self.controller = controller if controller is not None else JobController()

    def handle(self, message):
        if not isinstance(message, dict) or message.get("version") != 1:
            raise ValueError("Expected version 1 command")
        command = message.get("command")
        if command == "submit":
            job = self.controller.submit(AnimationRequest(**message["request"]))
        elif command == "prepare":
            job = self.controller.prepare(message["job_id"])
        elif command == "cancel":
            job = self.controller.cancel(message["job_id"])
        elif command == "retry":
            job = self.controller.retry(message["job_id"])
        elif command == "get":
            job = self.controller.get(message["job_id"])
        else:
            raise ValueError("Unsupported planning command")
        return {"version": 1, "ok": True, "job": asdict(job),
                "events": [asdict(e) for e in self.controller.drain_structured_events()]}

    def process_line(self, line):
        try:
            if len(line) > 65536:
                raise ValueError("Command too large")
            response = self.handle(json.loads(line))
        except (ValueError, TypeError, KeyError, OverflowError) as exc:
            response = {"version": 1, "ok": False, "error": str(exc)}
        return json.dumps(response, allow_nan=False)


def main():
    bridge = PlanningBridge()
    for line in sys.stdin:
        print(bridge.process_line(line), flush=True)


if __name__ == "__main__":
    main()
