"""Trusted-host activity registry. Unknown or active sources fail closed."""
from threading import RLock
from contextlib import contextmanager

SOURCES = frozenset({
    "microphone", "speech_output", "conversation", "research",
    "coding", "image_generation", "video_generation", "music_generation",
    "rigging", "animation", "evolution",
})


class ActivityBus:
    def __init__(self):
        self._lock = RLock()
        self._states = {}

    def report(self, source, active, *, owner_authorized=False):
        if owner_authorized is not True:
            return False
        if source not in SOURCES or type(active) is not bool:
            raise ValueError("invalid_activity_signal")
        with self._lock:
            self._states[source] = active
        return True

    @contextmanager
    def activity_scope(self, source, *, owner_authorized=False):
        """Report active for the duration of trusted host work; always release."""
        if owner_authorized is not True:
            raise PermissionError("activity_scope_unauthorized")
        if source not in SOURCES:
            raise ValueError("invalid_activity_signal")
        self.report(source, True, owner_authorized=True)
        try:
            yield
        finally:
            self.report(source, False, owner_authorized=True)

    def snapshot(self):
        with self._lock:
            return {"known_sources": sorted(self._states),
                    "active_sources": sorted(k for k,v in self._states.items() if v),
                    "unknown_sources": sorted(SOURCES - self._states.keys())}

    def idle_confirmed(self):
        state = self.snapshot()
        return not state["active_sources"] and not state["unknown_sources"]
