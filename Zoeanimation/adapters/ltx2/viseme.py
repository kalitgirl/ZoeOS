"""Local phoneme-driven mouth targets; caller supplies aligned phonemes."""
from dataclasses import dataclass
import math
from .expression import Expression, FacialTargets, compose

@dataclass(frozen=True)
class Mouth:
    jaw: float = 0
    roundness: float = 0
    spread: float = 0
    seal: float = 0

SHAPES = {
    "sil": Mouth(), "p": Mouth(seal=1), "b": Mouth(seal=1),
    "m": Mouth(seal=1), "a": Mouth(.85), "ɑ": Mouth(.85),
    "i": Mouth(.25,0,.85), "u": Mouth(.25,.9),
    "o": Mouth(.55,.8), "ə": Mouth(.35), "e": Mouth(.45,0,.5),
    "f": Mouth(.15), "v": Mouth(.15), "s": Mouth(.15,0,.5),
    "t": Mouth(.2), "d": Mouth(.2), "n": Mouth(.2),
}

@dataclass(frozen=True)
class Cue:
    start: float
    end: float
    phoneme: str

def sample(cues: tuple[Cue,...], time: float) -> Mouth:
    if not math.isfinite(time) or time < 0:
        raise ValueError("Invalid speech time")
    previous = 0.0
    for cue in cues:
        if not all(math.isfinite(v) for v in (cue.start,cue.end)) or cue.start < previous or cue.end <= cue.start:
            raise ValueError("Invalid or overlapping phoneme cues")
        if cue.phoneme not in SHAPES:
            raise ValueError("Unsupported phoneme: "+cue.phoneme)
        previous = cue.end
    for cue in cues:
        if cue.start <= time < cue.end:
            return SHAPES[cue.phoneme]
    return Mouth()

@dataclass(frozen=True)
class SpeechFace:
    face: FacialTargets
    mouth: Mouth

def combine(expression: Expression, blink: float, mouth: Mouth) -> SpeechFace:
    if not all(math.isfinite(v) and 0 <= v <= 1 for v in
               (mouth.jaw,mouth.roundness,mouth.spread,mouth.seal)):
        raise ValueError("Invalid mouth target")
    face = compose(expression,blink)
    jaw = max(mouth.jaw, expression.jaw_open*.2)*(1-mouth.seal)
    return SpeechFace(face,Mouth(jaw,mouth.roundness,mouth.spread,mouth.seal))
