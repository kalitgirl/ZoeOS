"""Speaker similarity policy only; requires a verified external embedding model."""
from dataclasses import dataclass
import math

@dataclass(frozen=True)
class SpeakerDecision:
    similarity: float | None
    status: str

def compare(enrolled, observed, *, accept=.85, reject=.55):
    if not all(math.isfinite(v) for v in (accept,reject)) or not -1 <= reject < accept <= 1:
        raise ValueError("Invalid similarity thresholds")
    if enrolled is None or observed is None:
        return SpeakerDecision(None,"unknown")
    if len(enrolled)!=len(observed) or not 1 <= len(enrolled) <= 4096:
        raise ValueError("Invalid embedding dimensions")
    if any(not math.isfinite(v) for vector in (enrolled,observed) for v in vector):
        raise ValueError("Nonfinite embedding")
    a=math.hypot(*enrolled)
    b=math.hypot(*observed)
    if not math.isfinite(a) or not math.isfinite(b) or min(a,b)<1e-12:
        return SpeakerDecision(None,"unknown")
    score=max(-1.,min(1.,math.fsum((x/a)*(y/b) for x,y in zip(enrolled,observed))))
    status="candidate_match" if score>=accept else "candidate_nonmatch" if score<=reject else "unknown"
    return SpeakerDecision(score,status)
