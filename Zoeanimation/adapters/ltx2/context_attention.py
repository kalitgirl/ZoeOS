"""Contextual gaze arbitration; explicit local targets, no camera or UI access."""
from dataclasses import dataclass
import math
from .gaze_tracking import GazePose, GazeTracker, target

PRIORITY = {"user": 3, "pointing": 2, "interface": 1}

@dataclass(frozen=True)
class AttentionFrame:
    source: str | None
    gaze: GazePose

class ContextAttention:
    def __init__(self):
        self.tracker = GazeTracker()
        self.requests = {}
        self.selected = None
        self.last = 0.

    def _check(self, now):
        if type(now) not in (int, float) or not math.isfinite(now) or not self.last <= now <= 1e9:
            raise ValueError("Expected monotonic local seconds")

    def _choose(self, now):
        source = max(self.requests, key=PRIORITY.get, default=None)
        xyz = self.requests[source][0] if source else None
        selected = (source, xyz) if source else None
        if selected != self.selected:
            if xyz is None:
                self.tracker.release(now)
            else:
                self.tracker.look_at(*xyz, now)
            self.selected = selected

    def _advance(self, now):
        self._check(now)
        # Process expiry at its actual time, even when rendering is sparse.
        for expiry in sorted({end for _, end in self.requests.values() if end <= now}):
            self.requests = {k: v for k, v in self.requests.items() if v[1] > expiry}
            self._choose(expiry)
        self.last = now

    def request(self, source, xyz, *, now, ttl=1.):
        if source not in PRIORITY or type(ttl) not in (int,float) or not math.isfinite(ttl) or not .1 <= ttl <= 10.:
            raise ValueError("Invalid attention request")
        xyz = tuple(xyz)
        target(*xyz) if len(xyz) == 3 else self._invalid_target()
        self._advance(now)
        self.requests[source] = (xyz, now+ttl)
        self._choose(now)

    @staticmethod
    def _invalid_target():
        raise ValueError("Expected three target coordinates")

    def clear(self, source, now):
        if source not in PRIORITY:
            raise ValueError("Unknown attention source")
        self._advance(now)
        self.requests.pop(source, None)
        self._choose(now)

    def sample(self, now):
        self._advance(now)
        return AttentionFrame(self.selected[0] if self.selected else None, self.tracker.sample(now))
