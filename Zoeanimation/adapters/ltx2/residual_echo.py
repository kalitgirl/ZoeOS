"""Experimental residual attenuation; never certifies echo-clean audio."""
from dataclasses import dataclass
import math
import struct

@dataclass(frozen=True)
class ResidualResult:
    pcm: bytes
    gain: float
    reason: str

def suppress(pcm: bytes, *, echo_correlation: float, reference_rms: float,
             user_activity: bool, alignment_verified: bool,
             minimum_gain: float = .5) -> ResidualResult:
    if not isinstance(pcm,bytes) or not pcm or len(pcm)%2 or len(pcm)>9600:
        raise ValueError("Expected bounded PCM16 frame")
    if any(type(v) is not bool for v in (user_activity,alignment_verified)):
        raise ValueError("Expected boolean evidence")
    if any(not math.isfinite(v) or not 0 <= v <= 1 for v in (echo_correlation,reference_rms)):
        raise ValueError("Invalid audio evidence")
    if not math.isfinite(minimum_gain) or not .5 <= minimum_gain <= 1:
        raise ValueError("Invalid minimum gain")
    if user_activity or not alignment_verified or reference_rms < .003 or echo_correlation < .9:
        return ResidualResult(pcm,1.,"protective_bypass")
    gain = 1-(1-minimum_gain)*min(1.,max(0.,(echo_correlation-.9)/(1.-.9)))
    output = bytearray()
    for (sample,) in struct.iter_unpack("<h",pcm):
        output.extend(struct.pack("<h",round(sample*gain)))
    return ResidualResult(bytes(output),gain,"echo_dominant_attenuation")
