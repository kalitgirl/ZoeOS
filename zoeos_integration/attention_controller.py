"""RC102 renderer-neutral attention coordinator; no renderer activation."""
from .visual_attention import VisualAttention
from .gaze_tracking import GazeTracker
from time import monotonic


class AttentionController:
    def __init__(self, *, clock=monotonic):
        self.attention = VisualAttention(clock=clock)
        self.tracker = GazeTracker()

    def report(self, kind, point, *, ttl=2.0):
        self.attention.report(kind, point, ttl=ttl)

    def release(self, kind):
        self.attention.release(kind)

    def reset(self):
        self.attention.clear()
        self.tracker = GazeTracker()

    def step(self, origin, travel, *, dt, activity="idle", reduced_motion=False):
        # Unknown activity fails closed. Do not retain a previous head pose.
        safe = activity in ("idle", "listening", "thinking", "speaking", "working")
        selected = self.attention.select(activity=activity, reduced_motion=reduced_motion)
        pose = self.tracker.step(selected["point"], origin, travel, dt=dt,
                                 reduced_motion=reduced_motion if safe else True)
        return {"attention_kind": selected["kind"], **pose}
