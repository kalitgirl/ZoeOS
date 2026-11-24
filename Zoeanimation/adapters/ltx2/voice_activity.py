"""Energy-based activity detection, not speaker recognition or neural VAD."""
from dataclasses import dataclass
import math
import struct

@dataclass(frozen=True)
class Activity:
    start_sample: int
    rms: float
    active: bool
    pcm: bytes

class VoiceActivity:
    def __init__(self, sample_rate=16000, frame_ms=20):
        if type(sample_rate) is not int or not 8000 <= sample_rate <= 48000:
            raise ValueError("Invalid sample rate")
        if type(frame_ms) is not int or not 10 <= frame_ms <= 30 or sample_rate*frame_ms%1000:
            raise ValueError("Invalid frame duration")
        self.rate = sample_rate
        self.samples = sample_rate*frame_ms//1000
        self.reset()

    def reset(self):
        self.pending = b""
        self.position = 0
        self.noise = .001
        self.attack = 0
        self.release = 0
        self.active = False

    def feed(self, pcm: bytes) -> tuple[Activity,...]:
        if not isinstance(pcm,bytes) or len(pcm)%2 or len(pcm)>self.rate*2:
            raise ValueError("Expected at most one second of mono PCM16")
        data = self.pending+pcm
        size = self.samples*2
        result = []
        end = len(data)//size*size
        for offset in range(0,end,size):
            frame = data[offset:offset+size]
            rms = math.sqrt(sum((v[0]/32768)**2 for v in struct.iter_unpack("<h",frame))/self.samples)
            above = rms > max(.003,self.noise*3)
            if above:
                self.attack += 1
                self.release = 0
                if self.attack >= 2:
                    self.active = True
            else:
                self.attack = 0
                self.release += 1
                if self.release >= 10:
                    self.active = False
                if not self.active:
                    self.noise = .98*self.noise+.02*rms
            result.append(Activity(self.position,rms,self.active,frame))
            self.position += self.samples
        self.pending = data[end:]
        return tuple(result)
