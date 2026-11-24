"""Opt-in session-local enrolment; no recording, persistence or model download."""
import math
from .speaker_gate import compare

class SpeakerEnrolment:
    def __init__(self):
        self.clear()

    def clear(self):
        self._reference = None
        self._model = None

    def enrol(self, embeddings, *, model_id: str, consent: bool = False):
        if consent is not True:
            raise ValueError("Explicit enrolment consent required")
        if not isinstance(model_id,str) or not model_id.strip():
            raise ValueError("Model identity required")
        if not 3 <= len(embeddings) <= 10:
            raise ValueError("Expected three to ten reference embeddings")
        vectors = []
        size = len(embeddings[0])
        if not 1 <= size <= 4096:
            raise ValueError("Invalid embedding dimension")
        for vector in embeddings:
            if len(vector)!=size or any(not math.isfinite(x) for x in vector):
                raise ValueError("Invalid embedding")
            norm = math.hypot(*vector)
            if not math.isfinite(norm) or norm < 1e-12:
                raise ValueError("Invalid embedding norm")
            vectors.append(tuple(x/norm for x in vector))
        centroid = tuple(math.fsum(v[i] for v in vectors)/len(vectors) for i in range(size))
        norm = math.hypot(*centroid)
        if norm < .5:
            raise ValueError("Inconsistent reference embeddings")
        self._reference = tuple(x/norm for x in centroid)
        self._model = model_id

    def evaluate(self, embedding, *, model_id: str):
        if self._model is None or model_id != self._model:
            return compare(None,None)
        return compare(self._reference,embedding)
