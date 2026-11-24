"""Playback-driven face targets, independent of the actual renderer."""
from dataclasses import dataclass
from .expression import Expression, FacialTargets
from .viseme import Cue, Mouth, combine
from .coarticulation import Articulation
from .speech_clock import SpeechClock

@dataclass(frozen=True)
class FaceFrame:
    session: int
    position: float
    speaking: bool
    face: FacialTargets
    articulation: Articulation

class SpeechFaceController:
    def __init__(self):
        self.clock = SpeechClock()

    def start(self, cues: tuple[Cue,...], duration: float) -> int:
        return self.clock.start(cues, duration)

    def stop(self, session: int) -> bool:
        return self.clock.stop(session)

    def frame(self, session: int, position: float, *,
              expression: Expression = Expression(),
              blink: float = 0., playing: bool = True) -> FaceFrame | None:
        if type(playing) is not bool:
            raise ValueError("Expected playback state")
        speech = self.clock.frame(session,position,playing)
        if speech is None:
            return None
        a = speech.articulation
        composed = combine(expression,blink,a.mouth)
        # Neutral speech channels when paused or stopped; expression remains independent.
        mouth = composed.mouth if speech.active else Mouth()
        return FaceFrame(session,position,speech.active,composed.face,
            Articulation(mouth,a.tongue_tip,a.tongue_back,a.lip_bite))
