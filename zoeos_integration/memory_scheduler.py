"""Host-driven idle scheduling. No autonomous worker or paid services."""
from threading import Lock
from time import monotonic
from .memory_preparation import prepare_slice


class MemoryScheduler:
    def __init__(self, controller, *, clock=monotonic):
        self.controller = controller
        self.clock = clock
        self._gate = Lock()
        self._last = float("-inf")

    def tick(self, *, activity, microphone_active, speech_active, task_active):
        if activity != "idle" or any(flag is not False for flag in
                (microphone_active, speech_active, task_active)):
            return {"status": "busy"}
        if self.controller.encoder is None:
            return {"status": "disabled"}
        if not self._gate.acquire(blocking=False):
            return {"status": "busy"}
        try:
            if self.clock() - self._last < 1:
                return {"status": "cooldown"}
            if not self.controller.lock.acquire(blocking=False):
                return {"status": "busy"}
            try:
                self._last = self.clock()
                result = prepare_slice(self.controller.memory, self.controller.encoder,
                                       max_items=1, budget_seconds=0.1, clock=self.clock)
                return {"status": "prepared", **result}
            except Exception:
                return {"status": "unavailable"}
            finally:
                self.controller.lock.release()
        finally:
            self._gate.release()
