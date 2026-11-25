"""Offline coarticulation targets for pre-aligned English phonemes."""
from dataclasses import dataclass
import math
from .viseme import Mouth, Cue, SHAPES

@dataclass(frozen=True)
class Articulation:
    mouth: Mouth
    tongue_tip: float = 0
    tongue_back: float = 0
    lip_bite: float = 0

def shape(phoneme: str) -> Articulation:
    extra = {
        "æ": Mouth(.75), "ɪ": Mouth(.3,0,.6), "ʊ": Mouth(.3,.65),
        "ɛ": Mouth(.5,0,.45), "ʌ": Mouth(.6), "ɒ": Mouth(.65,.5),
        "ɔ": Mouth(.5,.75), "ɜ": Mouth(.4), "θ": Mouth(.2),
        "ð": Mouth(.2), "ʃ": Mouth(.2,.4), "ʒ": Mouth(.2,.4),
        "k": Mouth(.3), "g": Mouth(.3), "ŋ": Mouth(.25),
        "l": Mouth(.3), "ɹ": Mouth(.25,.3), "r": Mouth(.25,.3),
        "h": Mouth(.4), "w": Mouth(.2,.95), "j": Mouth(.2,0,.7),
        "tʃ": Mouth(.25,.4), "dʒ": Mouth(.25,.4),
    }
    mouth = extra.get(phoneme, SHAPES.get(phoneme))
    if mouth is None:
        raise ValueError("Unsupported phoneme: "+phoneme)
    return Articulation(mouth, .8 if phoneme in ("t","d","n","l","θ","ð") else 0,
                        .8 if phoneme in ("k","g","ŋ") else 0,
                        .85 if phoneme in ("f","v") else 0)

def mix(a: Articulation, b: Articulation, u: float) -> Articulation:
    u = u*u*(3-2*u)
    def lerp(x,y): return x+(y-x)*u
    m = Mouth(*(lerp(getattr(a.mouth,k),getattr(b.mouth,k))
                for k in ("jaw","roundness","spread","seal")))
    return Articulation(m,lerp(a.tongue_tip,b.tongue_tip),
                        lerp(a.tongue_back,b.tongue_back),lerp(a.lip_bite,b.lip_bite))

def sample(cues: tuple[Cue,...], time: float, transition: float = .04) -> Articulation:
    if not math.isfinite(time) or time < 0 or not math.isfinite(transition) or transition <= 0:
        raise ValueError("Invalid articulation timing")
    previous = 0.0
    for c in cues:
        if not all(math.isfinite(v) for v in (c.start,c.end)) or c.start < previous or c.end <= c.start:
            raise ValueError("Invalid cue sequence")
        shape(c.phoneme)
        previous = c.end
    for i,c in enumerate(cues):
        if c.start <= time < c.end:
            current = shape(c.phoneme)
            width = min(transition,(c.end-c.start)/2)
            before = shape(cues[i-1].phoneme) if i and cues[i-1].end == c.start else shape("sil")
            after = shape(cues[i+1].phoneme) if i+1<len(cues) and cues[i+1].start == c.end else shape("sil")
            if time-c.start < width:
                boundary = mix(before,current,.5) if i and cues[i-1].end == c.start else before
                return mix(boundary,current,(time-c.start)/width)
            if c.end-time < width:
                boundary = mix(current,after,.5) if i+1<len(cues) and cues[i+1].start == c.end else after
                return mix(current,boundary,1-(c.end-time)/width)
            return current
    return shape("sil")
