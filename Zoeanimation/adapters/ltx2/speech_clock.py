"""Audio playback clock adapter; does not play audio or extract phonemes."""
from dataclasses import dataclass
import math
from .viseme import Cue
from .coarticulation import Articulation, sample, shape

@dataclass(frozen=True)
class SpeechFrame:
    session: int
    position: float
    articulation: Articulation
    active: bool

class SpeechClock:
    def __init__(self):
        self._session = 0
        self._cues: tuple[Cue, ...] = ()
        self._duration = 0.0
        self._active = False

    def start(self, cues: tuple[Cue, ...], duration: float) -> int:
        if not math.isfinite(duration) or duration <= 0:
            raise ValueError("Invalid audio duration")
        cues = tuple(cues)
        sample(cues, 0)
        if cues and cues[-1].end > duration:
            raise ValueError("Phoneme cue exceeds audio duration")
        self._session += 1
        self._cues, self._duration, self._active = cues, duration, True
        return self._session

    def stop(self, session: int) -> bool:
        if session != self._session:
            return False
        self._active = False
        self._cues = ()
        return True

    def frame(self, session: int, position: float, playing: bool = True) -> SpeechFrame | None:
        """Use actual audio playhead seconds, not wall-clock elapsed time."""
        if session != self._session:
            return None
        if not math.isfinite(position) or position < 0:
            raise ValueError("Invalid audio playhead")
        if position >= self._duration:
            self.stop(session)
        active = self._active and playing
        articulation = sample(self._cues, position) if active else shape("sil")
        return SpeechFrame(session, position, articulation, active)
