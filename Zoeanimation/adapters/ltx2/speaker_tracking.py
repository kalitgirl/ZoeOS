"""Experimental online embedding clustering, not overlapping speaker separation."""
from dataclasses import dataclass
import math
from .speaker_gate import compare

@dataclass(frozen=True)
class SpeakerTurn:
    start: float
    end: float
    speaker: str | None
    status: str

class SpeakerTracker:
    def __init__(self, model_id: str, max_speakers: int = 8):
        if not isinstance(model_id,str) or not model_id.strip():
            raise ValueError("Model identity required")
        if type(max_speakers) is not int or not 1 <= max_speakers <= 32:
            raise ValueError("Invalid speaker capacity")
        self.model_id = model_id
        self.capacity = max_speakers
        self.clear()

    def clear(self):
        self.references = []
        self.end = 0.
        self.dimension = None

    def observe(self, embedding, *, start: float, end: float,
                model_id: str, overlap: bool = False) -> SpeakerTurn:
        if not all(math.isfinite(x) for x in (start,end)) or not self.end <= start < end:
            raise ValueError("Expected chronological nonoverlapping windows")
        if model_id != self.model_id or type(overlap) is not bool:
            raise ValueError("Invalid model or overlap evidence")
        if overlap or embedding is None:
            self.end = end
            return SpeakerTurn(start,end,None,"overlap" if overlap else "unknown")
        if not 1 <= len(embedding) <= 4096 or any(not math.isfinite(x) for x in embedding):
            raise ValueError("Invalid embedding")
        if self.dimension is not None and len(embedding)!=self.dimension:
            raise ValueError("Embedding dimension changed")
        norm = math.hypot(*embedding)
        if not math.isfinite(norm) or norm < 1e-12:
            raise ValueError("Invalid embedding norm")
        vector = tuple(x/norm for x in embedding)
        scores = sorted(((compare(ref,vector).similarity,i) for i,ref in enumerate(self.references)),reverse=True)
        speaker = None
        status = "unknown"
        if scores and scores[0][0]>=.85 and (len(scores)==1 or scores[0][0]-scores[1][0]>=.08):
            speaker = scores[0][1]
            status = "candidate_match"
        elif (not scores or scores[0][0]<=.55) and len(self.references)<self.capacity:
            speaker = len(self.references)
            self.references.append(vector)
            self.dimension = len(vector)
            status = "new_anonymous_speaker"
        self.end = end
        return SpeakerTurn(start,end,None if speaker is None else f"speaker-{speaker+1}",status)
