"""Optional target-conditioned separation contract; no bundled model."""
from dataclasses import dataclass
from typing import Protocol
import math

class Separator(Protocol):
    model_id: str
    def separate(self, pcm: bytes, sample_rate: int, embedding: tuple[float,...]) -> bytes: ...

@dataclass(frozen=True)
class Extraction:
    pcm: bytes | None
    status: str

def extract(provider: Separator | None, pcm: bytes, embedding: tuple[float,...] | None,
            *, approved_model_id: str | None = None, consent: bool = False,
            sample_rate: int = 16000) -> Extraction:
    if type(sample_rate) is not int or sample_rate != 16000:
        raise ValueError("Expected 16 kHz mono PCM16")
    if not isinstance(pcm,bytes) or len(pcm)%2 or not 3200 <= len(pcm) <= 320000:
        raise ValueError("Expected 0.1–10 seconds of audio")
    if consent is not True or embedding is None:
        return Extraction(None,"enrolment_required")
    if provider is None or not approved_model_id or provider.model_id != approved_model_id:
        return Extraction(None,"approved_separator_required")
    if not 1 <= len(embedding) <= 4096 or any(not math.isfinite(v) for v in embedding):
        raise ValueError("Invalid target embedding")
    norm=math.hypot(*embedding)
    if not math.isfinite(norm) or abs(norm-1)>.001:
        raise ValueError("Expected normalized target embedding")
    output=provider.separate(pcm,sample_rate,embedding)
    if not isinstance(output,bytes) or len(output)!=len(pcm):
        raise ValueError("Separator must preserve PCM duration")
    return Extraction(output,"unverified_extraction")
