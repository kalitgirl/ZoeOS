"""Decode framewise CTC token IDs; no model loading or inference."""
from .alignment import AlignedPhone
import math

def decode(ids: tuple[int,...], vocabulary: tuple[str,...], blank: int,
           frame_seconds: float, duration: float) -> tuple[AlignedPhone,...]:
    if not all(math.isfinite(v) and v > 0 for v in (frame_seconds,duration)):
        raise ValueError("Invalid frame timing")
    if type(blank) is not int or not 0 <= blank < len(vocabulary):
        raise ValueError("Invalid blank token")
    if any(type(i) is not int or not 0 <= i < len(vocabulary) for i in ids):
        raise ValueError("Invalid token ID")
    if ids and (len(ids)-1)*frame_seconds >= duration:
        raise ValueError("Frames exceed audio duration")
    result = []
    start = 0
    while start < len(ids):
        token = ids[start]
        end = start+1
        while end < len(ids) and ids[end] == token:
            end += 1
        if token != blank:
            symbol = vocabulary[token]
            if not symbol.strip():
                raise ValueError("Empty nonblank token")
            result.append(AlignedPhone(symbol,start*frame_seconds,
                                       min(duration,end*frame_seconds)))
        start = end
    return tuple(result)
