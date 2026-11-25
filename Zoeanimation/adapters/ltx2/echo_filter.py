"""Experimental mono NLMS filter. Requires aligned playback and external double-talk evidence."""
import math
from dataclasses import dataclass

@dataclass(frozen=True)
class EchoResult:
    pcm: bytes
    input_rms: float
    residual_rms: float
    adapted: bool

class EchoFilter:
    def __init__(self, taps: int = 256, step: float = .15):
        if type(taps) is not int or not 16 <= taps <= 2048:
            raise ValueError("Invalid filter length")
        if not math.isfinite(step) or not 0 < step <= 1:
            raise ValueError("Invalid adaptation step")
        import numpy as np
        self.taps = taps
        self.step = step
        self.weights = np.zeros(taps,dtype=np.float64)
        self.history = np.zeros(taps,dtype=np.float64)

    def reset(self):
        self.weights.fill(0)
        self.history.fill(0)

    def process(self, microphone: bytes, reference: bytes, *,
                adapt: bool = False) -> EchoResult:
        import numpy as np
        if type(adapt) is not bool:
            raise ValueError("Explicit adaptation flag required")
        if any(not isinstance(x,bytes) for x in (microphone,reference)):
            raise ValueError("Expected PCM16 bytes")
        if not microphone or len(microphone)!=len(reference) or len(microphone)%2 or len(microphone)>9600:
            raise ValueError("Expected equal bounded PCM16 frames")
        mic = np.frombuffer(microphone,dtype="<i2").astype(np.float64)/32768
        ref = np.frombuffer(reference,dtype="<i2").astype(np.float64)/32768
        residual = np.empty_like(mic)
        adapted = False
        for i,(m,r) in enumerate(zip(mic,ref)):
            self.history[1:] = self.history[:-1]
            self.history[0] = r
            error = m-float(np.dot(self.weights,self.history))
            residual[i] = error
            energy = float(np.dot(self.history,self.history))
            if adapt and energy > 1e-5:
                self.weights += self.step*error*self.history/(energy+1e-6)
                np.clip(self.weights,-2,2,out=self.weights)
                adapted = True
        pcm = np.clip(np.rint(residual*32768),-32768,32767).astype("<i2").tobytes()
        return EchoResult(pcm,float(np.sqrt(np.mean(mic**2))),
                          float(np.sqrt(np.mean(residual**2))),adapted)
