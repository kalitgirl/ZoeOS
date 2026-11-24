"""Playback reference buffer, not an acoustic echo canceller."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Reference:
    start_sample: int
    pcm: bytes

class EchoReference:
    def __init__(self, sample_rate: int = 16000, history_seconds: int = 3):
        if type(sample_rate) is not int or not 8000 <= sample_rate <= 48000:
            raise ValueError("Invalid sample rate")
        if type(history_seconds) is not int or not 1 <= history_seconds <= 10:
            raise ValueError("Invalid history")
        self.capacity = sample_rate * history_seconds
        self.reset()

    def reset(self):
        self.start = 0
        self.data = b""

    def append(self, start_sample: int, pcm: bytes):
        if type(start_sample) is not int or start_sample < 0:
            raise ValueError("Invalid sample position")
        if not isinstance(pcm,bytes) or not pcm or len(pcm)%2 or len(pcm)>2*self.capacity:
            raise ValueError("Invalid PCM reference")
        if self.data and start_sample != self.start + len(self.data)//2:
            raise ValueError("Discontinuous playback reference; reset required")
        if not self.data:
            self.start = start_sample
        self.data += pcm
        excess = max(0,len(self.data)//2-self.capacity)
        self.data = self.data[2*excess:]
        self.start += excess

    def read(self, start_sample: int, samples: int) -> Reference | None:
        if type(start_sample) is not int or start_sample < 0 or type(samples) is not int or not 0 < samples <= self.capacity:
            raise ValueError("Invalid reference range")
        offset = start_sample-self.start
        if offset < 0 or offset+samples > len(self.data)//2:
            return None
        return Reference(start_sample,self.data[2*offset:2*(offset+samples)])
