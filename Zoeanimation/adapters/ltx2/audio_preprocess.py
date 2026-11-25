"""Optional NumPy/SciPy audio preparation; no downloads or model execution."""
from dataclasses import dataclass
import math

@dataclass(frozen=True)
class PreparedAudio:
    waveform: object
    sample_rate: int
    rms: float
    silent: bool

def prepare(pcm: bytes, source_rate: int, target_rate: int = 16000,
            channels: int = 1, normalize: bool = False,
            silence_rms: float = .001) -> PreparedAudio:
    if any(type(v) is not int or not 1 <= v <= 192000 for v in (source_rate,target_rate)):
        raise ValueError("Invalid sample rate")
    if type(channels) is not int or channels not in (1,2):
        raise ValueError("Expected mono or stereo PCM")
    if not isinstance(pcm,bytes) or not pcm or len(pcm)%(2*channels):
        raise ValueError("Invalid PCM16 input")
    if len(pcm)/(2*channels*source_rate)>30:
        raise ValueError("Audio exceeds 30 seconds")
    if type(normalize) is not bool or not math.isfinite(silence_rms) or not 0 <= silence_rms <= 1:
        raise ValueError("Invalid preprocessing configuration")
    import numpy as np
    wave = np.frombuffer(pcm,dtype="<i2").astype(np.float32).reshape(-1,channels).mean(axis=1)/32768
    if source_rate != target_rate:
        from scipy.signal import resample_poly
        divisor = math.gcd(source_rate,target_rate)
        wave = resample_poly(wave,target_rate//divisor,source_rate//divisor).astype(np.float32)
    rms = float(np.sqrt(np.mean(wave.astype(np.float64)**2)))
    silent = rms <= silence_rms
    if normalize:
        wave = np.zeros_like(wave) if silent else (wave-wave.mean())/np.sqrt(wave.var()+1e-7)
    return PreparedAudio(np.ascontiguousarray(wave,dtype=np.float32),target_rate,rms,silent)
