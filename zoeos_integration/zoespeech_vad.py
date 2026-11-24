"""Experimental energy-based VAD for 16 kHz mono signed PCM16.

Not a speech classifier. Each session owns its own detector.
"""
import math
import struct
from collections import deque

FRAME_BYTES = 640


class VoiceActivity:
    def __init__(self):
        self.history = deque(maxlen=10)
        self.active = []
        self.onset = 0
        self.quiet = 0
        self.noise = 100.0

    def feed(self, frame):
        """Consume exactly 20 ms; return completed PCM segment or None."""
        if not isinstance(frame, bytes) or len(frame) != FRAME_BYTES:
            raise ValueError("invalid_vad_frame")
        samples = struct.unpack("<320h", frame)
        rms = math.sqrt(sum(x*x for x in samples) / 320)
        loud = rms >= max(250.0, self.noise * 3.0)
        if not self.active:
            self.history.append(frame)
            self.onset = self.onset + 1 if loud else 0
            if not loud:
                self.noise = min(1000.0, 0.98*self.noise + 0.02*rms)
            if self.onset >= 3:
                self.active = list(self.history)
                self.history.clear()
                self.quiet = 0
            return None
        self.active.append(frame)
        self.quiet = 0 if loud else self.quiet + 1
        if self.quiet >= 20:
            return self.flush()
        if len(self.active) >= 200:
            segment = b"".join(self.active)
            # Keep 200 ms of context and remain active across forced boundaries.
            self.active = self.active[-10:]
            return segment
        return None

    def flush(self):
        segment = b"".join(self.active) if self.active else None
        self.active.clear()
        self.history.clear()
        self.onset = self.quiet = 0
        return segment
