"""Experimental delay estimation; correlation is not proof of echo-free audio."""
from dataclasses import dataclass
import math

@dataclass(frozen=True)
class DelayEstimate:
    samples: int
    correlation: float
    confident: bool

def estimate(microphone: bytes, playback: bytes, max_delay: int,
             threshold: float = .7) -> DelayEstimate | None:
    """Playback ends at microphone window end on a shared sample clock."""
    if any(not isinstance(x,bytes) or not x or len(x)%2 for x in (microphone,playback)):
        raise ValueError("Expected nonempty PCM16")
    n = len(microphone)//2
    if type(max_delay) is not int or not 0 <= max_delay <= 24000 or not 160 <= n <= 48000:
        raise ValueError("Invalid estimation window")
    if len(playback)//2 != n+max_delay:
        raise ValueError("Reference must cover entire delay search")
    if not math.isfinite(threshold) or not 0 < threshold <= 1:
        raise ValueError("Invalid threshold")
    import numpy as np
    from scipy.signal import correlate
    mic = np.frombuffer(microphone,dtype="<i2").astype(np.float64)/32768
    ref = np.frombuffer(playback,dtype="<i2").astype(np.float64)/32768
    mic -= mic.mean()
    energy = np.dot(mic,mic)
    if energy/n < 1e-8:
        return None
    sums = np.concatenate(([0.],np.cumsum(ref)))
    squares = np.concatenate(([0.],np.cumsum(ref*ref)))
    variance = np.maximum(0,squares[n:]-squares[:-n]-(sums[n:]-sums[:-n])**2/n)
    valid = variance/n >= 1e-8
    if not valid.any():
        return None
    corr = correlate(ref,mic,mode="valid",method="fft")
    scores = np.full(len(corr),-1.)
    scores[valid] = np.clip(corr[valid]/np.sqrt(energy*variance[valid]),-1,1)
    index = int(np.argmax(scores))
    score = float(scores[index])
    return DelayEstimate(max_delay-index,score,score>=threshold)
