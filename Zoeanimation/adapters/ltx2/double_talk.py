"""Conservative adaptation gate; not a speaker identity classifier."""
from dataclasses import dataclass
import math

@dataclass(frozen=True)
class Decision:
    adapt: bool
    possible_double_talk: bool
    reason: str

class DoubleTalkGate:
    def __init__(self, hold_seconds=.25):
        if not math.isfinite(hold_seconds) or not 0 <= hold_seconds <= 2:
            raise ValueError("Invalid hold duration")
        self.hold_seconds = hold_seconds
        self.remaining = 0.

    def reset(self):
        self.remaining = 0.

    def observe(self, *, dt, reference_rms, microphone_rms, correlation,
                user_activity, alignment_verified):
        if not math.isfinite(dt) or not 0 < dt <= .1:
            raise ValueError("Invalid frame duration")
        if any(not math.isfinite(v) or not 0 <= v <= 1
               for v in (reference_rms,microphone_rms,correlation)):
            raise ValueError("Invalid audio evidence")
        if any(type(v) is not bool for v in (user_activity,alignment_verified)):
            raise ValueError("Expected boolean evidence")
        if not alignment_verified or reference_rms < .003:
            self.remaining = self.hold_seconds
            return Decision(False,user_activity,"reference_unavailable")
        possible = user_activity or (microphone_rms > .003 and correlation < .8)
        if possible:
            self.remaining = self.hold_seconds
            return Decision(False,True,"possible_double_talk")
        self.remaining = max(0.,self.remaining-dt)
        if self.remaining > 1e-9:
            return Decision(False,False,"adaptation_hold")
        if microphone_rms < .003 or correlation < .8:
            return Decision(False,False,"insufficient_echo_evidence")
        return Decision(True,False,"echo_dominant_candidate")
