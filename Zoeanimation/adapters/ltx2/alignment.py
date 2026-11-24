"""Alignment provider boundary. No model or audio inference is bundled."""
from dataclasses import dataclass
from typing import Protocol
import math
from .viseme import Cue
from .coarticulation import shape

@dataclass(frozen=True)
class AlignedPhone:
    symbol: str
    start: float
    end: float

class AlignmentProvider(Protocol):
    def align(self, pcm: bytes, sample_rate: int, transcript: str,
              locale: str) -> tuple[AlignedPhone, ...]: ...

ALIASES = {"": "sil", "<sil>": "sil", "sp": "sil", "ɡ": "g",
           "ɐ": "ə", "ɚ": "ə", "z": "s", "ɫ": "l"}
DIPHTHONGS = {"eɪ": ("e","ɪ"), "aɪ": ("a","ɪ"),
              "ɔɪ": ("ɔ","ɪ"), "əʊ": ("ə","ʊ"),
              "aʊ": ("a","ʊ"), "ɪə": ("ɪ","ə"),
              "eə": ("e","ə"), "ʊə": ("ʊ","ə")}

def normalize(phones: tuple[AlignedPhone,...], duration: float) -> tuple[Cue,...]:
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Invalid audio duration")
    result = []
    previous = 0.0
    for phone in phones:
        if not all(math.isfinite(v) for v in (phone.start,phone.end)) or not previous <= phone.start < phone.end <= duration:
            raise ValueError("Invalid alignment interval")
        symbol = phone.symbol.strip().replace("ˈ","").replace("ˌ","").replace("ː","")
        symbol = ALIASES.get(symbol,symbol)
        parts = DIPHTHONGS.get(symbol,(symbol,))
        for i,part in enumerate(parts):
            shape(part)
            start = phone.start+(phone.end-phone.start)*i/len(parts)
            end = phone.end if i+1 == len(parts) else phone.start+(phone.end-phone.start)*(i+1)/len(parts)
            if end <= start:
                raise ValueError("Alignment interval too short")
            result.append(Cue(start,end,part))
        previous = phone.end
    return tuple(result)

def align_pcm(provider: AlignmentProvider, pcm: bytes, sample_rate: int,
              transcript: str) -> tuple[Cue,...]:
    """Accept mono signed 16-bit little-endian PCM from a local caller."""
    if type(sample_rate) is not int or sample_rate <= 0 or not pcm or len(pcm)%2 or not transcript.strip():
        raise ValueError("Invalid PCM or transcript")
    duration = len(pcm)/(2*sample_rate)
    return normalize(provider.align(pcm,sample_rate,transcript,"en-GB"),duration)
