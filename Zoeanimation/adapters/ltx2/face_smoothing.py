"""Time-based semantic facial interpolation; no renderer or artwork mutation."""
from .face_receiver import FaceReceiver, CHANNELS, number


def neutral():
    return {"channels": dict.fromkeys(CHANNELS, 0.),
            "lids": {k: {"upper_travel": 0., "lower_travel": 0.} for k in ("left", "right")},
            "eyelashes": {"visible": True, "attachment": "upper_lid"},
            "head_tilt_degrees": 0.}


def mix(a, b, progress):
    u = min(1., max(0., progress))
    u = u*u*(3-2*u)
    def lerp(x, y):
        return x*(1-u)+y*u
    return {"channels": {k: lerp(a["channels"][k], b["channels"][k]) for k in CHANNELS},
            "lids": {side: {k: lerp(a["lids"][side][k], b["lids"][side][k])
                            for k in ("upper_travel", "lower_travel")} for side in ("left", "right")},
            "eyelashes": {"visible": True, "attachment": "upper_lid"},
            "head_tilt_degrees": lerp(a["head_tilt_degrees"], b["head_tilt_degrees"])}


class SmoothFaceReceiver:
    def __init__(self, timeout=.25, transition=.04, recovery=.12):
        if not number(transition,.005,.1) or not number(recovery,.02,.5):
            raise ValueError("Invalid smoothing duration")
        self.receiver = FaceReceiver(timeout)
        self.transition, self.recovery = transition, recovery
        self.source = neutral()
        self.last_seen = None

    def _check(self, now):
        if not number(now,0,1e12) or (self.last_seen is not None and now < self.last_seen):
            raise ValueError("Invalid monotonic timestamp")

    def _pose(self, now):
        r = self.receiver
        if r.target is None:
            return neutral(), False
        elapsed = now-r.last_time
        pose = mix(self.source, r.target, min(elapsed,r.timeout)/self.transition)
        if elapsed < r.timeout:
            return pose, True
        return mix(pose, neutral(), (elapsed-r.timeout)/self.recovery), False

    def accept(self, data, now):
        self._check(now)
        previous, _ = self._pose(now)
        accepted = self.receiver.accept(data,now)
        self.last_seen = now
        if accepted:
            self.source = previous
        return accepted

    def sample(self, now):
        self._check(now)
        pose, active = self._pose(now)
        self.last_seen = now
        pose["active"] = active
        return pose
