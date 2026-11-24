"""Session-local visual attention selection, independent of rendering."""
from math import isfinite
from time import monotonic

PRIORITY = {"pointer": 10, "conversation_text": 20, "task": 30,
            "interaction": 40, "owner_focus": 50}
MAX_TTL = 15.0


class VisualAttention:
    def __init__(self, *, clock=monotonic):
        self.clock = clock
        self._targets = {}

    def report(self, kind, point, *, ttl=2.0):
        if kind not in PRIORITY:
            raise ValueError("invalid_attention_kind")
        if type(ttl) not in (int, float) or not isfinite(ttl) or not 0 < ttl <= MAX_TTL:
            raise ValueError("invalid_attention_ttl")
        if not isinstance(point, (tuple, list)) or len(point) != 2 or any(
                type(v) not in (int, float) or not isfinite(v) or abs(v) > 100000 for v in point):
            raise ValueError("invalid_attention_point")
        self._targets[kind] = (tuple(point), self.clock() + ttl)

    def release(self, kind):
        self._targets.pop(kind, None)

    def clear(self):
        self._targets.clear()

    def select(self, *, activity="idle", reduced_motion=False):
        now = self.clock()
        self._targets = {k: v for k, v in self._targets.items() if v[1] > now}
        if reduced_motion is not False or activity not in {"idle", "listening", "thinking", "speaking", "working"}:
            return {"kind": "neutral", "point": None}
        allowed = set(PRIORITY)
        if activity != "idle":
            allowed.discard("pointer")
        candidates = self._targets.keys() & allowed
        if not candidates:
            return {"kind": "neutral", "point": None}
        kind = max(candidates, key=PRIORITY.__getitem__)
        return {"kind": kind, "point": self._targets[kind][0]}
