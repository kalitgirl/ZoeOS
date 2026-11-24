"""Local attention timing and gaze smoothing; no rig execution."""
from dataclasses import dataclass
import math
import random
from .gaze import Gaze, Blink, sample_blink

@dataclass(frozen=True)
class AttentionFrame:
    gaze: Gaze
    blink: Blink

class AttentionController:
    def __init__(self, seed: int | None = None):
        self._rng = random.Random(seed)
        self._time = 0.0
        self._next = self._rng.uniform(2.5, 6.0)
        self._duration = .18
        self._gaze = Gaze(0, 0, 0, 0)

    def advance(self, target: Gaze, dt: float) -> AttentionFrame:
        values = (target.left_yaw, target.right_yaw, target.pitch, target.head_pitch)
        if not math.isfinite(dt) or not 0 <= dt <= 1:
            raise ValueError("Frame interval must be between zero and one second")
        if not all(math.isfinite(v) and abs(v) <= limit
                   for v, limit in zip(values, (30, 30, 20, 25))):
            raise ValueError("Gaze target outside configured limits")
        self._time += dt
        while self._time >= self._next + self._duration:
            self._next += self._duration + self._rng.uniform(2.5, 6.0)
        alpha = -math.expm1(-dt / .12)
        previous = (self._gaze.left_yaw, self._gaze.right_yaw,
                    self._gaze.pitch, self._gaze.head_pitch)
        self._gaze = Gaze(*(a + (b-a)*alpha for a,b in zip(previous,values)))
        return AttentionFrame(self._gaze, sample_blink(self._time-self._next, self._duration))
