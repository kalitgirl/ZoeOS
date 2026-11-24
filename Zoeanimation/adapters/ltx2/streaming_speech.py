"""Incremental aligned speech cues, driven by an external audio playhead."""
import math
from .viseme import Cue
from .coarticulation import sample, shape

class StreamingSpeech:
    def __init__(self):
        self.session = 0
        self.active = False
        self.cues = ()
        self.position = 0.0
        self.duration = None

    def start(self):
        self.session += 1
        self.active = True
        self.cues = ()
        self.position = 0.0
        self.duration = None
        return self.session

    def append(self, session, cues):
        if session != self.session or not self.active or self.duration is not None:
            return False
        batch = tuple(cues)
        if len(self.cues) + len(batch) > 10000:
            raise ValueError("Speech cue capacity exceeded")
        if batch and batch[0].start < self.position:
            raise ValueError("Cue arrives behind playback position")
        candidate = self.cues + batch
        sample(candidate, 0)
        self.cues = candidate
        return True

    def finish(self, session, duration):
        if session != self.session or not self.active or self.duration is not None:
            return False
        if not math.isfinite(duration) or duration < self.position or duration <= 0:
            raise ValueError("Invalid final duration")
        if self.cues and self.cues[-1].end > duration:
            raise ValueError("Cue exceeds final duration")
        self.duration = duration
        return True

    def interrupt(self, session):
        if session != self.session:
            return False
        self.active = False
        self.cues = ()
        return True

    def frame(self, session, position, playing=True):
        if session != self.session:
            return None
        if not math.isfinite(position) or position < self.position:
            raise ValueError("Streaming playhead must be monotonic")
        self.position = position
        if self.duration is not None and position >= self.duration:
            self.interrupt(session)
        return sample(self.cues, position) if self.active and playing else shape("sil")
